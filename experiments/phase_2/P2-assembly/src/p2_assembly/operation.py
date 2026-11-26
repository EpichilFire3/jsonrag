"""One whole operation written under a reference policy and in each serialisation (the P2-assembly spec, requirements
1 to 5)."""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from itertools import islice
from typing import Literal, NamedTuple, cast
from urllib.parse import unquote

from langchain_core.utils.json_schema import _retrieve_ref, dereference_refs
from pydantic import JsonValue

from jsonrag.contracts import UnitGraph, UnitRecord
from jsonrag.openapi import NAME_MAPS
from p1_retrieval.chunkers import count_o200k_tokens
from p1_retrieval.partitions import copied_parameter_pointers, copy_inherited
from p2_assembly.serialisations import SERIALISATIONS, Serialisation, is_round_trip, write

Policy = Literal["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]

BUDGETS = {"budgeted-1k": 1_000, "budgeted-4k": 4_000, "budgeted-16k": 16_000}
# Requirement 80: the smallest measured ratio of a serialisation's tokens to minified's (0.80 and 1.00 over 2,716
# renders and passes), rounded down. A written text under its bound is a defect, and a pass over budget / bound in
# minified tokens cannot fit, so it is not written.
RATIO_BOUNDS: dict[Serialisation, float] = {
    "unquoted": 0.75,
    "pretty": 0.95,
    "yaml": 0.95,
    "ts-like": 0.95,
    "flat-paths": 0.95,
}
# Requirement 79: the smallest context window among the carried LLMs (gpt-oss-20b). A render above it is over the line.
LINE = 131_072
ALWAYS_WRITTEN: tuple[Serialisation, ...] = ("minified", "pretty")  # so every operation has a size under each policy
NODE_CAP = 2_000_000  # requirement 31: an expansion past this is recorded as over the cap and not rendered

_LIBRARY_ERRORS = (KeyError, ValueError, TypeError, AttributeError)  # what _retrieve_ref and the traversal raise

JsonObject = dict[str, JsonValue]


@dataclass(frozen=True)
class Render:
    text: str
    is_round_trip: bool | None  # None when over the cap: there is no text to read back
    tokens: int | None  # None when over the cap or unwritten: no count a reader could take for a real one
    is_over_budget: bool = False
    is_over_cap: bool = False
    library_failure: str | None = None  # the library's error when deref-control cannot process the operation
    ratio_defect: str | None = None  # "pass <n> ratio <r>" when its tokens over minified's are under the bound
    is_over_the_line: bool = False  # requirement 79: counted when written, no text and no count when unwritten
    inlined: frozenset[str] = frozenset()  # pointers of the components whose content the render holds
    tree: JsonValue = field(default=None, compare=False, repr=False)  # the object as written, None without text

    @property
    def outcome(self) -> Literal["rendered", "over the node cap", "library failure", "over the line"]:
        """What became of the render: text, or why there is none. A render over the line that was counted has text."""
        if self.library_failure:
            return "library failure"
        if self.is_over_cap:
            return "over the node cap"
        return "over the line" if self.is_over_the_line and self.tokens is None else "rendered"

    def fits(self, budget: int) -> bool:
        """An over-cap render has no text and no token count, and fits no budget."""
        return self.tokens is not None and self.tokens <= budget


class _OverCap(Exception):
    pass


class _Expansion(NamedTuple):
    tree: JsonValue
    has_omitted: bool
    inlined: frozenset[str]
    has_seen: bool


class _Expander:
    """Inlines the document's own `$ref`s in a node. A reference on the expansion path becomes `$circular` and any
    other revisit `$seen`; with a depth limit a reference that many hops deep becomes `$omitted`. A marker carries the
    `$ref` as written. Which sites are references is the adapter's rule: an x- value is opaque, and a key in a
    name-map mapping is a name."""

    def __init__(self, graph: UnitGraph, depth_limit: int | None) -> None:
        self.graph = graph
        self.depth_limit = depth_limit
        self.has_omitted = False
        self.has_seen = False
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
            self.has_seen = True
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
        return _Expansion(expander.expand(node), expander.has_omitted, frozenset(expander.seen), expander.has_seen)
    except _OverCap:
        return None


class _Passes:
    """The node unexpanded, then expanded one level deeper per pass until nothing is cut or a pass passes the node
    cap. Passes are built when first asked for and shared by every serialisation."""

    def __init__(self, graph: UnitGraph, node: JsonValue) -> None:
        self.cache = [_Expansion(node, False, frozenset(), False)]
        self.later = self.generate(graph, node)

    def generate(self, graph: UnitGraph, node: JsonValue) -> Iterator[_Expansion]:
        depth = 1
        while expansion := _expand(graph, node, depth):
            yield expansion
            if not expansion.has_omitted:
                return
            depth += 1

    def __iter__(self) -> Iterator[_Expansion]:
        index = 0
        while True:
            if index == len(self.cache):
                expansion = next(self.later, None)
                if expansion is None:
                    return
                self.cache.append(expansion)
            yield self.cache[index]
            index += 1


def _library_nodes(obj: object, full_schema: JsonObject, refs: set[str], nodes: list[int], resolved: set[str]) -> None:
    """Counts the tree langchain's dereference_refs (skip_keys=[]) builds from obj, without building it: every dict
    with a "$ref" key is a reference wherever it sits, a cycle is a reference already being resolved by its text as
    written, and its siblings are kept. A reference the library cannot resolve raises here as it does there. `resolved`
    collects the same-document pointers it resolves, which are the components its tree inlines."""
    nodes[0] += 1
    if nodes[0] > NODE_CAP:
        raise _OverCap
    if isinstance(obj, list):
        for item in obj:
            _library_nodes(item, full_schema, refs, nodes, resolved)
    elif isinstance(obj, dict):
        ref = obj.get("$ref")
        if "$ref" in obj and ref not in refs:
            refs.add(ref)
            if isinstance(ref, str) and ref.startswith("#"):
                resolved.add(unquote(ref[1:]))
            _library_nodes(_retrieve_ref(ref, full_schema), full_schema, refs, nodes, resolved)
            refs.remove(ref)
        for key, value in obj.items():
            if key != "$ref":
                _library_nodes(value, full_schema, refs, nodes, resolved)


def _library_pointers(node: JsonValue, full_schema: JsonObject) -> frozenset[str] | None:
    """The pointers the library's traversal resolves, None when it passes the node cap."""
    resolved: set[str] = set()
    try:
        _library_nodes(node, full_schema, set(), [0], resolved)
    except _OverCap:
        return None
    return frozenset(resolved)


def find_operation(graph: UnitGraph, operation_id: str) -> UnitRecord:
    return next(unit for unit in graph.units if unit.id == operation_id and unit.type == "operation")


class References(NamedTuple):
    reachable: frozenset[str]  # pointers of the components the parameters, request body and 2xx responses reach
    weights: Mapping[str, int]  # each reachable pointer's field-count weight (requirement 59)
    is_cycles_only_same: bool  # inline-stub's text is what inlining every occurrence but a cycle's would give


def _weight(pointer: str, graph: UnitGraph) -> int:
    """Requirement 59: a schema component weighs the properties it declares in its own `properties` (at least 1);
    any other component (parameter, response, request body, header ...) weighs 0 and is still followed. A schema is
    a target under `components/schemas` or `definitions`, or a `schema` member of a wrapper."""
    segments = pointer.split("/")
    if not (segments[1:3] == ["components", "schemas"] or segments[1:2] == ["definitions"] or segments[-1] == "schema"):
        return 0
    target = graph.resolve(pointer)
    properties = target.get("properties") if isinstance(target, dict) else None
    return max(1, len(properties)) if isinstance(properties, dict) else 1


def measure_references(graph: UnitGraph, operation_id: str) -> References:
    """The operation's references as the card's inlined coverage and the cycles-only comparison need them. A component
    is reached once however often or by whatever cycle; a `$seen` marker is exactly a site cycles-only inlining would
    expand, so the two texts are the same when inline-stub emits none. An operation past the node cap has neither
    set nor comparison, and is `References(frozenset(), {}, False)`."""
    node = copy_inherited(find_operation(graph, operation_id), graph)
    if not isinstance(node, dict):
        return References(frozenset(), {}, True)
    responses = node.get("responses")
    successes = {k: v for k, v in responses.items() if str(k).startswith("2")} if isinstance(responses, dict) else {}
    kept = {"parameters": node.get("parameters"), "requestBody": node.get("requestBody"), "responses": successes}
    reachable = _expand(graph, kept, None)
    whole = _expand(graph, node, None)
    if reachable is None or whole is None:
        return References(frozenset(), {}, False)
    weights = {pointer: _weight(pointer, graph) for pointer in reachable.inlined}
    return References(reachable.inlined, weights, not whole.has_seen)


def is_field_visible(graph: UnitGraph, operation_id: str, render: Render, pointer: str) -> bool:
    """Requirements 9, 41 and 68: whether the content at the document pointer is in this render of the operation. The
    pointer must lie in the operation itself, in a path-level parameter the render copies, or under a component the
    render inlined (one shown later as `$seen` or `$circular` was inlined first and counts). A field whose own node is
    a `$ref` counts only when the reference is expanded: each target along its chain of references is inlined. A render
    with no text shows nothing."""
    if render.tokens is None:
        return False
    unit = find_operation(graph, operation_id)
    shown = (unit.id.partition("#")[2], *copied_parameter_pointers(unit), *render.inlined)
    if not any(pointer == place or pointer.startswith(f"{place}/") for place in shown):
        return False
    return _is_expanded(graph, pointer, render.inlined)


def _is_expanded(graph: UnitGraph, pointer: str, inlined: frozenset[str]) -> bool:
    """Whether the node at the pointer, if it is a reference, has its content in the render: every target along the
    chain is among the inlined components (a cycle of references is inlined all the way round)."""
    followed: set[str] = set()
    node = graph.resolve(pointer)
    while isinstance(node, dict) and isinstance(ref := node.get("$ref"), str):
        target = unquote(ref[1:])
        if not ref.startswith("#") or target not in inlined:
            return False
        if target in followed:
            return True
        followed.add(target)
        try:
            node = graph.resolve(target)
        except LookupError:
            return False
    return True


def render_operation(
    graph: UnitGraph,
    operation_id: str,
    policy: Policy = "pointers",
    on_write: Callable[[Serialisation, int], None] | None = None,
) -> dict[Serialisation, Render]:
    """The operation's method and path on a first line, then its object with the path-level parameters copied in and
    every `x-` key and example kept, its references handled by the policy, in each serialisation. The method and path
    are the unit's display name; no breadcrumb line follows. Round-trip is checked on the text as returned, its first
    line cut off.

    A budgeted policy keeps, per serialisation, the deepest pass whose text is within its budget. When even the
    unexpanded render is over it, that render is sent whole and flagged. A render past the node cap has no text.

    on_write, when given, is called with the serialisation and the pass number each time a budgeted search writes a
    pass's text for judging (a pass requirement 80's bound rules out is never reported). It changes nothing kept."""
    unit = find_operation(graph, operation_id)
    node = copy_inherited(unit, graph)

    minified: dict[int, Render] = {}  # every ratio and pass bound reads a pass's minified count, so it is made once

    def render(expansion: _Expansion, serialisation: Serialisation) -> Render:
        """Not yet round-trip checked: only the render a search keeps is read back, by `finish`."""
        if serialisation == "minified" and id(expansion) in minified:
            return minified[id(expansion)]
        text = f"{unit.display_name}\n{write(expansion.tree, serialisation)}"
        result = Render(text, None, count_o200k_tokens(text), inlined=expansion.inlined, tree=expansion.tree)
        if serialisation == "minified":
            minified[id(expansion)] = result
        return result

    def count_minified(expansion: _Expansion) -> int:
        return cast(int, render(expansion, "minified").tokens)

    def check_ratio(expansion: _Expansion, serialisation: Serialisation, number: int) -> Render:
        """The render, marked when its ratio to the same pass in minified is under the serialisation's bound. A
        serialisation the minified count rules out as over the line is not written (requirement 79)."""
        if serialisation not in ALWAYS_WRITTEN and count_minified(expansion) > LINE / RATIO_BOUNDS[serialisation]:
            return Render("", None, None, is_over_the_line=True)
        if on_write is not None:
            on_write(serialisation, number)
        result = render(expansion, serialisation)
        bound = RATIO_BOUNDS.get(serialisation)
        ratio = cast(int, result.tokens) / count_minified(expansion)
        if bound is not None and ratio < bound:
            return replace(result, ratio_defect=f"pass {number} ratio {ratio:.3f}")
        return result

    def finish(result: Render, serialisation: Serialisation) -> Render:
        if result.is_over_the_line:
            return result
        if cast(int, result.tokens) > LINE:  # counted and never read back: requirement 79
            return replace(result, is_over_the_line=True)
        body = result.text.partition("\n")[2]
        return replace(result, is_round_trip=is_round_trip(body, result.tree, serialisation))

    if policy in BUDGETS:
        passes = _Passes(graph, node)
        return {
            serialisation: finish(
                _keep_deepest(passes, count_minified, check_ratio, serialisation, BUDGETS[policy]), serialisation
            )
            for serialisation in SERIALISATIONS
        }
    expansion: _Expansion | None
    if policy == "pointers":
        expansion = _Expansion(node, False, frozenset(), False)
    elif policy == "deref-control":
        # The library has no node cap, and a cyclic or shared component can make its output exponential, so its
        # traversal is first counted here, nothing built, to find out whether it passes the cap.
        full_schema = cast(JsonObject, graph.resolve(""))
        # Requirement 55: what the library raises for a reference it cannot process (a pointer it cannot walk, a
        # `$ref` that is not a string) is the render's result, not a stop.
        try:
            pointers = _library_pointers(node, full_schema)
            tree = (
                dereference_refs(cast(JsonObject, node), full_schema=full_schema, skip_keys=[])
                if pointers is not None
                else None
            )
        except _LIBRARY_ERRORS as error:
            failure = f"{type(error).__name__}: {error}"
            return {serialisation: Render("", None, None, library_failure=failure) for serialisation in SERIALISATIONS}
        expansion = None if tree is None or pointers is None else _Expansion(tree, False, pointers, False)
    else:
        expansion = _expand(graph, node, None)
    if expansion is None:
        return {serialisation: Render("", None, None, is_over_cap=True) for serialisation in SERIALISATIONS}
    return {
        serialisation: finish(check_ratio(expansion, serialisation, 0), serialisation)
        for serialisation in SERIALISATIONS
    }


def _keep_deepest(
    passes: _Passes,
    count_minified: Callable[[_Expansion], int],
    check_ratio: Callable[[_Expansion, Serialisation, int], Render],
    serialisation: Serialisation,
    budget: int,
) -> Render:
    """A pass is not always larger than the one before (a reference cut at one depth is met again, shallower, in a
    later place), so every pass is judged and the last one within the budget is kept. A pass whose minified count is
    over budget / the serialisation's bound cannot fit in it and is not written (requirement 80). A ratio defect does
    not end the search, since the kept render must be the one a search that wrote every pass keeps: the first defect
    found is carried on the kept render."""
    kept = check_ratio(passes.cache[0], serialisation, 0)
    defect = kept.ratio_defect
    if kept.fits(budget):
        largest = budget / RATIO_BOUNDS.get(serialisation, 1.0)
        for number, expansion in islice(enumerate(passes), 1, None):
            if count_minified(expansion) > largest:
                continue
            candidate = check_ratio(expansion, serialisation, number)
            defect = defect or candidate.ratio_defect
            if candidate.fits(budget):
                kept = candidate
    return replace(kept, ratio_defect=defect, is_over_budget=not kept.fits(budget))


def ratio_defects(operation_id: str, policy: Policy, renders: Mapping[Serialisation, Render]) -> list[str]:
    """ "<operation id> <policy> <serialisation> pass <n> ratio <r>" for each render under its serialisation's bound."""
    return [
        f"{operation_id} {policy} {serialisation} {render.ratio_defect}"
        for serialisation, render in renders.items()
        if render.ratio_defect
    ]
