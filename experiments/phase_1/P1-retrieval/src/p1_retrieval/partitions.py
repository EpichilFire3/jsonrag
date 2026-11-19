"""The card's three partition strategies over the unit graph: operation, operation+component and leaf (the plan's
section 2.1). Each segment holds one unit, or one leaf of a unit, and projects to a hit through the evaluation
package's segment locator. operation+component links each component schema to the operations that reference it and
expands a component it ranks into those operations (the card's Addendum 1, item B)."""

import json
from bisect import bisect_left
from collections.abc import Collection, Iterator, Mapping, Sequence

from pydantic import JsonValue

from jsonrag.contracts import Hit, NodeId, Segment, UnitGraph, UnitRecord
from jsonrag.pointers import escape, resolve, unescape
from jsonrag.provisional import PartitionStrategy, Ranked
from jsonrag_eval.locators import SegmentLocator

# RFC 9535, section 2.7: a member name in a Normalized Path escapes its quote, its backslash and every control
# character, the five with a short form by that form.
_NAME_ESCAPES = {
    ord("'"): "\\'",
    ord("\\"): "\\\\",
    **{code: f"\\u{code:04x}" for code in range(0x20)},
    0x08: "\\b",
    0x09: "\\t",
    0x0A: "\\n",
    0x0C: "\\f",
    0x0D: "\\r",
}


class OperationPartition(PartitionStrategy):
    """operation: one segment per method + path, its $refs left as pointers. The path-level parameters section 2.1
    copies in are the operation unit's inherited values, which its hit covers and its text holds."""

    def partition(self, graph: UnitGraph) -> list[Segment]:
        return [Segment(units=(unit.id,), leaf=None) for unit in graph.units if unit.type == "operation"]


class OperationComponentPartition(PartitionStrategy):
    """operation+component: the operation segments and one segment per component schema, in document order. Reusable
    parameters and responses get none, as under operation."""

    def partition(self, graph: UnitGraph) -> list[Segment]:
        return [Segment(units=(unit.id,), leaf=None) for unit in graph.units if unit.type in ("operation", "schema")]


class LeafPartition(PartitionStrategy):
    """leaf: one segment per leaf of every unit, in document order: each scalar and empty container a unit holds, the
    $ref strings that became edges included."""

    def partition(self, graph: UnitGraph) -> list[Segment]:
        segments = {}
        for unit in graph.units:
            root = unit.id.partition("#")[2]
            refs = (edge.path for edge in unit.edges if edge.path is not None)
            for path in (*unit.filterable, *unit.text, *unit.other, *refs):
                segments[root + path] = Segment(units=(unit.id,), leaf=path)
        return [segments[pointer] for pointer in _walk_leaves(graph.resolve(""), "") if pointer in segments]


def _walk_leaves(node: JsonValue, pointer: str) -> Iterator[str]:
    if isinstance(node, dict) and node:
        for key, value in node.items():
            yield from _walk_leaves(value, f"{pointer}/{escape(key)}")
    elif isinstance(node, list) and node:
        for index, value in enumerate(node):
            yield from _walk_leaves(value, f"{pointer}/{index}")
    else:
        yield pointer


def find_referrers(graph: UnitGraph) -> dict[NodeId, tuple[NodeId, ...]]:
    """Every component schema, to the operations that reference it, both in document order: those whose content
    reaches it through reference edges, directly or through other referenced content. An operation's content is its
    subtree and the path-level values it inherits; a referenced node leads on to the references sited under it, and
    reaches the component schema it is or lies in. References into other files are not followed."""
    targets: dict[str, str] = {}
    for unit in graph.units:
        root = unit.id.partition("#")[2]
        for edge in unit.edges:
            document, _, pointer = (edge.target or "").partition("#")
            if edge.type == "ref" and edge.path is not None and document == graph.document:
                targets[root + edge.path] = pointer
    sites = sorted(targets)
    components = {unit.id.partition("#")[2]: unit.id for unit in graph.units if unit.type == "schema"}
    referrers: dict[NodeId, list[NodeId]] = {component: [] for component in components.values()}
    for operation in (unit for unit in graph.units if unit.type == "operation"):
        inherited = (value.source.partition("#")[2] + value.path for value in operation.inherited)
        pending = [operation.id.partition("#")[2], *(targets[site] for site in inherited if site in targets)]
        seen: set[str] = set()
        reached: set[NodeId] = set()
        while pending:
            pointer = pending.pop()
            if pointer in seen:
                continue
            seen.add(pointer)
            tokens = pointer.split("/")
            ancestors = ("/".join(tokens[:end]) for end in range(len(tokens), 1, -1))
            reached.update(components[ancestor] for ancestor in ancestors if ancestor in components)
            # "0" follows "/" in code point order, so this slice is every site starting with pointer + "/".
            under = sites[bisect_left(sites, pointer + "/") : bisect_left(sites, pointer + "0")]
            pending += (targets[site] for site in under)
        for component in reached:
            referrers[component].append(operation.id)
    return {component: tuple(operations) for component, operations in referrers.items()}


def expand_components(
    ranked: Sequence[Ranked],
    segments: Sequence[Segment],
    referrers: Mapping[NodeId, Sequence[NodeId]],
    candidates: Collection[int],
    k: int,
) -> list[int]:
    """The top k of an operation+component ranking, as positions into the segments ranked. An operation takes its own
    slot. A component segment, a key of referrers, never does: the operations referencing it enter in its place,
    skipping those already listed and those outside candidates (the query's scope, less what its filters exclude),
    best own score first, then those ranked does not score, in position order, which is document order. ranked is the
    ranking at full admitted depth, every candidate scored, so the k-cut here is the only cut."""
    scores = {hit.position: hit.score for hit in ranked}
    units = [segment.units[0] for segment in segments]
    operations = {unit: position for position, unit in enumerate(units) if unit not in referrers}
    admitted = set(candidates)
    listed: dict[int, None] = {}
    for hit in ranked:
        unit = units[hit.position]
        if unit not in referrers:
            listed.setdefault(hit.position)
        else:
            positions = [operations[operation] for operation in referrers[unit] if operation in operations]
            entering = (p for p in positions if p in admitted and p not in listed)
            listed.update(dict.fromkeys(sorted(entering, key=lambda p: (p not in scores, -scores.get(p, 0.0), p))))
        if len(listed) >= k:
            break
    return list(listed)[:k]


def project_hits(graph: UnitGraph, segments: Sequence[Segment]) -> list[Hit]:
    """Each segment's hit: the graph's document, the minimal pointers its member units cover by the shared segment
    locator, and the text retrieval returns, which is what injected tokens count, whichever view was embedded. A
    leaf's text is its Normalized Path and value, as phase 0 wrote leaf records; a unit's is its subtree as minified
    JSON, $refs left as pointers, with its inherited values copied in."""
    locator = SegmentLocator(graph)
    units = {unit.id: unit for unit in graph.units}
    hits = []
    for segment in segments:
        if segment.leaf is None:
            nodes = (copy_inherited(units[unit_id], graph) for unit_id in segment.units)
            text = "\n".join(json.dumps(node, separators=(",", ":"), ensure_ascii=False) for node in nodes)
        else:
            text = write_leaf_text(graph, segment.units[0].partition("#")[2] + segment.leaf)
        hits.append(Hit(document=graph.document, pointers=locator.locate(segment), text=text))
    return hits


def copied_parameter_pointers(unit: UnitRecord) -> list[str]:
    """The document pointers of the path-level parameters a unit inherits, which copy_inherited copies in: one per
    parameter, in the path item's order, an overridden one left out because the adapter leaves it out of `inherited`."""
    items = dict.fromkeys((v.source.partition("#")[2], "/".join(v.path.split("/")[:3])) for v in unit.inherited)
    pointers = []
    for source, item in items:
        _, key, *index = item.split("/")
        if index and unescape(key) == "parameters":
            pointers.append(source + item)
    return pointers


def copy_inherited(unit: UnitRecord, graph: UnitGraph) -> JsonValue:
    """A unit's subtree with its path-level parameters copied in ahead of its own, as section 2.1 defines the operation
    level. Path-level servers are inherited too but are not copied: phase 0 copied parameters only."""
    node = graph.resolve(unit.id.partition("#")[2])
    values = [graph.resolve(pointer) for pointer in copied_parameter_pointers(unit)]
    if not values or not isinstance(node, dict):
        return node
    own = node.get("parameters", [])
    return {**node, "parameters": [*values, *(own if isinstance(own, list) else [own])]}


def find_owners(graph: UnitGraph, segments: Sequence[Segment]) -> list[NodeId | None]:
    """Each segment's owning operation, by find_owner of its unit; None for a unit the graph does not hold."""
    units = {unit.id: unit for unit in graph.units}
    return [find_owner(unit) if (unit := units.get(segment.units[0])) else None for segment in segments]


def find_owner(unit: UnitRecord) -> NodeId | None:
    """The owning operation of a segment of this unit: the unit when it is an operation, so a leaf names the operation
    whose /paths/<path>/<method> subtree holds it, and None when it lies outside every such subtree."""
    return unit.id if unit.type == "operation" else None


def write_leaf_text(graph: UnitGraph, pointer: str) -> str:
    """A leaf's text, as phase 0 wrote leaf records: its Normalized Path, ": ", and its value, a string as it is and
    any other value as JSON. The leaf partition's hit and its embedded text both read it."""
    value = graph.resolve(pointer)
    shown = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return f"{normalize_path(graph.resolve(''), pointer)}: {shown}"


def normalize_path(document: JsonValue, pointer: str) -> str:
    """The RFC 9535 Normalized Path of the node an RFC 6901 pointer names: $, then each step in brackets, a member
    name single-quoted and escaped, an array index bare. The document tells an index from a member named by digits."""
    steps = ["$"]
    node = document
    for token in pointer.split("/")[1:]:
        steps.append(f"[{token}]" if isinstance(node, list) else f"['{unescape(token).translate(_NAME_ESCAPES)}']")
        node = resolve(node, f"/{token}")
    return "".join(steps)
