"""One whole operation written under a reference policy and in each serialisation (the P2-assembly spec, requirements
1 to 5)."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from itertools import islice
from typing import Literal, NamedTuple, cast
from urllib.parse import unquote

import tiktoken
from langchain_core.utils.json_schema import dereference_refs
from pydantic import JsonValue

from jsonrag.contracts import UnitGraph
from p1_retrieval.partitions import copy_inherited
from p2_assembly.serialisations import SERIALISATIONS, Serialisation, is_round_trip, write

Policy = Literal["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]

BUDGETS = {"budgeted-1k": 1_000, "budgeted-4k": 4_000, "budgeted-16k": 16_000}
NODE_CAP = 2_000_000  # requirement 31: an expansion past this is recorded as over the cap and not rendered

JsonObject = dict[str, JsonValue]
_O200K = tiktoken.get_encoding("o200k_base")


@dataclass(frozen=True)
class Render:
    text: str
    is_round_trip: bool
    tokens: int
    is_over_budget: bool = False
    is_over_cap: bool = False

    def fits(self, budget: int) -> bool:
        """An over-cap render has no text, so its token count of zero cannot be left to say that it fits nothing."""
        return not self.is_over_cap and self.tokens <= budget


class _OverCap(Exception):
    pass


class _Expansion(NamedTuple):
    tree: JsonValue
    has_omitted: bool


class _Expander:
    """Inlines the document's own `$ref`s in a node. Deref-control inlines every occurrence and turns a reference on
    the expansion path into `{}`, as langchain's dereference_refs does; it only measures size, as the library writes
    deref-control's output. Otherwise a reference on the path becomes
    `$circular` and any other revisit `$seen`; with a depth limit a reference that many hops deep becomes `$omitted`.
    A marker carries the `$ref` as written."""

    def __init__(self, graph: UnitGraph, is_deref_control: bool, depth_limit: int | None) -> None:
        self.graph = graph
        self.is_deref_control = is_deref_control
        self.depth_limit = depth_limit
        self.has_omitted = False
        self.nodes = 0
        self.seen: set[str] = set()
        self.path: set[str] = set()

    def expand(self, node: JsonValue, hops: int = 0) -> JsonValue:
        self.nodes += 1
        if self.nodes > NODE_CAP:
            raise _OverCap
        if isinstance(node, list):
            return [self.expand(item, hops) for item in node]
        if not isinstance(node, dict):
            return node
        # An x- value is opaque to the adapter, so a $ref string in one is not a reference.
        members = {k: v if k.startswith("x-") else self.expand(v, hops) for k, v in node.items() if k != "$ref"}
        ref = node.get("$ref")
        if not isinstance(ref, str) or not ref.startswith("#"):
            return members if "$ref" not in node else {"$ref": ref, **members}
        pointer = unquote(ref[1:])
        try:
            target = self.graph.resolve(pointer)
        except LookupError:
            return {"$ref": ref, **members}
        return self.follow(ref, pointer, target, members, hops)

    def follow(self, ref: str, pointer: str, target: JsonValue, siblings: dict[str, JsonValue], hops: int) -> JsonValue:
        if pointer in self.path:
            return {} if self.is_deref_control else {"$circular": ref}
        if not self.is_deref_control and pointer in self.seen:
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


def _expand(graph: UnitGraph, node: JsonValue, is_deref_control: bool, depth_limit: int | None) -> _Expansion | None:
    """The node with its references handled, None when that passes the node cap."""
    expander = _Expander(graph, is_deref_control, depth_limit)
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
        while expansion := _expand(graph, node, False, depth):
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


def count_tokens(text: str) -> int:
    return len(_O200K.encode(text, disallowed_special=()))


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
        return Render(text, is_round_trip(body, tree, serialisation), count_tokens(text))

    if policy in BUDGETS:
        passes = _Passes(graph, node)
        return {
            serialisation: _keep_deepest(passes, render, serialisation, BUDGETS[policy])
            for serialisation in SERIALISATIONS
        }
    if policy == "pointers":
        return {serialisation: render(node, serialisation) for serialisation in SERIALISATIONS}
    # The library has no node cap, and a cyclic or shared component can make its output exponential, so the same
    # expansion is first run here, its tree thrown away, to find out whether it passes the cap.
    expansion = _expand(graph, node, policy == "deref-control", None)
    if expansion is None:
        return {serialisation: Render("", False, 0, is_over_cap=True) for serialisation in SERIALISATIONS}
    tree = (
        dereference_refs(cast(JsonObject, node), full_schema=cast(JsonObject, graph.resolve("")), skip_keys=[])
        if policy == "deref-control"
        else expansion.tree
    )
    return {serialisation: render(tree, serialisation) for serialisation in SERIALISATIONS}


def _keep_deepest(
    passes: _Passes, render: Callable[[JsonValue, Serialisation], Render], serialisation: Serialisation, budget: int
) -> Render:
    kept = render(passes.cache[0], serialisation)
    if kept.tokens > budget:
        return replace(kept, is_over_budget=True)
    for tree in islice(passes, 1, None):
        candidate = render(tree, serialisation)
        if candidate.tokens > budget:
            break
        kept = candidate
    return kept
