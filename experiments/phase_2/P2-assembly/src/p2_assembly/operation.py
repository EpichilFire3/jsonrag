"""One whole operation written under a reference policy and in each serialisation (the P2-assembly spec, requirements
1 to 5)."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from itertools import islice
from typing import Literal, NamedTuple, cast
from urllib.parse import unquote

from langchain_core.utils.json_schema import _retrieve_ref, dereference_refs
from pydantic import JsonValue

from jsonrag.contracts import UnitGraph
from jsonrag.openapi import NAME_MAPS
from p1_retrieval.chunkers import count_o200k_tokens
from p1_retrieval.partitions import copy_inherited
from p2_assembly.serialisations import SERIALISATIONS, Serialisation, is_round_trip, write

Policy = Literal["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]

BUDGETS = {"budgeted-1k": 1_000, "budgeted-4k": 4_000, "budgeted-16k": 16_000}
NODE_CAP = 2_000_000  # requirement 31: an expansion past this is recorded as over the cap and not rendered

_LIBRARY_ERRORS = (KeyError, ValueError, TypeError, AttributeError)  # what _retrieve_ref and the traversal raise

JsonObject = dict[str, JsonValue]


@dataclass(frozen=True)
class Render:
    text: str
    is_round_trip: bool | None  # None when over the cap: there is no text to read back
    tokens: int | None  # None when over the cap: no count a reader could take for a real one
    is_over_budget: bool = False
    is_over_cap: bool = False
    library_failure: str | None = None  # the library's error when deref-control cannot process the operation

    def fits(self, budget: int) -> bool:
        """An over-cap render has no text and no token count, and fits no budget."""
        return self.tokens is not None and self.tokens <= budget


class _OverCap(Exception):
    pass


class _Expansion(NamedTuple):
    tree: JsonValue
    has_omitted: bool


class _Expander:
    """Inlines the document's own `$ref`s in a node. A reference on the expansion path becomes `$circular` and any
    other revisit `$seen`; with a depth limit a reference that many hops deep becomes `$omitted`. A marker carries the
    `$ref` as written. Which sites are references is the adapter's rule: an x- value is opaque, and a key in a
    name-map mapping is a name."""

    def __init__(self, graph: UnitGraph, depth_limit: int | None) -> None:
        self.graph = graph
        self.depth_limit = depth_limit
        self.has_omitted = False
        self.nodes = 0
        self.seen: set[str] = set()
        self.path: set[str] = set()

    def expand(self, node: JsonValue, hops: int = 0, is_name_map: bool = False) -> JsonValue:
        """is_name_map: node's keys are names (it sits under a name-map keyword in a mapping that is not itself one)."""
        self.nodes += 1
        if self.nodes > NODE_CAP:
            raise _OverCap
        if isinstance(node, list):
            return [self.expand(item, hops) for item in node]
        if not isinstance(node, dict):
            return node
        members = {
            k: v if k.startswith("x-") and not is_name_map else self.expand(v, hops, k in NAME_MAPS and not is_name_map)
            for k, v in node.items()
            if k != "$ref" or is_name_map
        }
        ref = node.get("$ref")
        if is_name_map or not isinstance(ref, str) or not ref.startswith("#"):
            return members if is_name_map or "$ref" not in node else {"$ref": ref, **members}
        pointer = unquote(ref[1:])
        try:
            target = self.graph.resolve(pointer)
        except LookupError:
            return {"$ref": ref, **members}
        return self.follow(ref, pointer, target, members, hops)

    def follow(self, ref: str, pointer: str, target: JsonValue, siblings: dict[str, JsonValue], hops: int) -> JsonValue:
        if pointer in self.path:
            return {"$circular": ref}
        if pointer in self.seen:
            return {"$seen": ref}
        if self.depth_limit is not None and hops >= self.depth_limit:
            self.has_omitted = True
            return {"$omitted": ref}
        self.seen.add(pointer)
        self.path.add(pointer)
        try:
            inlined = self.expand(target, hops + 1)
            # Siblings of a $ref (OpenAPI 3.1) stay beside the inlined target; a marker stands alone.
            return {**inlined, **siblings} if isinstance(inlined, dict) else inlined
        finally:
            self.path.discard(pointer)


def _expand(graph: UnitGraph, node: JsonValue, depth_limit: int | None) -> _Expansion | None:
    """The node with its references handled, None when that passes the node cap."""
    expander = _Expander(graph, depth_limit)
    try:
        return _Expansion(expander.expand(node), expander.has_omitted)
    except _OverCap:
        return None


class _Passes:
    """The node unexpanded, then expanded one level deeper per pass until nothing is cut or a pass passes the node
    cap. Passes are built when first asked for and shared by every serialisation."""

    def __init__(self, graph: UnitGraph, node: JsonValue) -> None:
        self.cache = [node]
        self.later = self.generate(graph, node)

    def generate(self, graph: UnitGraph, node: JsonValue) -> Iterator[JsonValue]:
        depth = 1
        while expansion := _expand(graph, node, depth):
            yield expansion.tree
            if not expansion.has_omitted:
                return
            depth += 1

    def __iter__(self) -> Iterator[JsonValue]:
        index = 0
        while True:
            if index == len(self.cache):
                tree = next(self.later, None)
                if tree is None:
                    return
                self.cache.append(tree)
            yield self.cache[index]
            index += 1


def _library_nodes(obj: object, full_schema: JsonObject, refs: set[str], nodes: list[int]) -> None:
    """Counts the tree langchain's dereference_refs (skip_keys=[]) builds from obj, without building it: every dict
    with a "$ref" key is a reference wherever it sits, a cycle is a reference already being resolved by its text as
    written, and its siblings are kept. A reference the library cannot resolve raises here as it does there."""
    nodes[0] += 1
    if nodes[0] > NODE_CAP:
        raise _OverCap
    if isinstance(obj, list):
        for item in obj:
            _library_nodes(item, full_schema, refs, nodes)
    elif isinstance(obj, dict):
        ref = obj.get("$ref")
        if "$ref" in obj and ref not in refs:
            refs.add(ref)
            _library_nodes(_retrieve_ref(ref, full_schema), full_schema, refs, nodes)
            refs.remove(ref)
        for key, value in obj.items():
            if key != "$ref":
                _library_nodes(value, full_schema, refs, nodes)


def _library_fits(node: JsonValue, full_schema: JsonObject) -> bool:
    try:
        _library_nodes(node, full_schema, set(), [0])
    except _OverCap:
        return False
    return True


def render_operation(graph: UnitGraph, operation_id: str, policy: Policy = "pointers") -> dict[Serialisation, Render]:
    """The operation's method and path on a first line, then its object with the path-level parameters copied in and
    every `x-` key and example kept, its references handled by the policy, in each serialisation. The method and path
    are the unit's display name; no breadcrumb line follows. Round-trip is checked on the text as returned, its first
    line cut off.

    A budgeted policy keeps, per serialisation, the deepest pass whose text is within its budget. When even the
    unexpanded render is over it, that render is sent whole and flagged. A render past the node cap has no text."""
    unit = next(unit for unit in graph.units if unit.id == operation_id and unit.type == "operation")
    node = copy_inherited(unit, graph)

    def render(tree: JsonValue, serialisation: Serialisation) -> Render:
        body = write(tree, serialisation)
        text = f"{unit.display_name}\n{body}"
        return Render(text, is_round_trip(body, tree, serialisation), count_o200k_tokens(text))

    if policy in BUDGETS:
        passes = _Passes(graph, node)
        return {
            serialisation: _keep_deepest(passes, render, serialisation, BUDGETS[policy])
            for serialisation in SERIALISATIONS
        }
    if policy == "pointers":
        return {serialisation: render(node, serialisation) for serialisation in SERIALISATIONS}
    if policy == "deref-control":
        # The library has no node cap, and a cyclic or shared component can make its output exponential, so its
        # traversal is first counted here, nothing built, to find out whether it passes the cap.
        full_schema = cast(JsonObject, graph.resolve(""))
        # Requirement 55: what the library raises for a reference it cannot process (a pointer it cannot walk, a
        # `$ref` that is not a string) is the render's result, not a stop.
        try:
            is_fitting = _library_fits(node, full_schema)
            tree = (
                dereference_refs(cast(JsonObject, node), full_schema=full_schema, skip_keys=[]) if is_fitting else None
            )
        except _LIBRARY_ERRORS as error:
            failure = f"{type(error).__name__}: {error}"
            return {
                serialisation: Render("", None, None, library_failure=failure) for serialisation in SERIALISATIONS
            }
    else:
        expansion = _expand(graph, node, None)
        tree = expansion.tree if expansion else None
    if tree is None:
        return {serialisation: Render("", None, None, is_over_cap=True) for serialisation in SERIALISATIONS}
    return {serialisation: render(tree, serialisation) for serialisation in SERIALISATIONS}


def _keep_deepest(
    passes: _Passes, render: Callable[[JsonValue, Serialisation], Render], serialisation: Serialisation, budget: int
) -> Render:
    """A pass is not always larger than the one before (a reference cut at one depth is met again, shallower, in a
    later place), so every pass is tried and the last one within the budget is kept."""
    kept = render(passes.cache[0], serialisation)
    if not kept.fits(budget):
        return replace(kept, is_over_budget=True)
    for tree in islice(passes, 1, None):
        candidate = render(tree, serialisation)
        if candidate.fits(budget):
            kept = candidate
    return kept
