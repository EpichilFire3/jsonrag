"""The card's three partition strategies over the unit graph: operation, operation+component and leaf (the plan's
section 2.1). Each segment holds one unit, or one leaf of a unit, and projects to a hit through the evaluation
package's segment locator."""

import json
from collections.abc import Iterator, Sequence

from jsonrag_eval.locators import SegmentLocator
from pydantic import JsonValue

from jsonrag.contracts import Hit, NodeId, Segment, UnitGraph, UnitRecord
from jsonrag.pointers import escape, resolve, unescape
from jsonrag.provisional import PartitionStrategy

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
            nodes = (_copy_inherited(units[unit_id], graph) for unit_id in segment.units)
            text = "\n".join(json.dumps(node, separators=(",", ":"), ensure_ascii=False) for node in nodes)
        else:
            pointer = segment.units[0].partition("#")[2] + segment.leaf
            value = graph.resolve(pointer)
            shown = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            text = f"{normalize_path(graph.resolve(''), pointer)}: {shown}"
        hits.append(Hit(document=graph.document, pointers=locator.locate(segment), text=text))
    return hits


def _copy_inherited(unit: UnitRecord, graph: UnitGraph) -> JsonValue:
    """A unit's subtree with the values it inherits copied in: an operation's path-level parameters ahead of its own,
    and the path-level servers, which it inherits only when it declares none."""
    node = graph.resolve(unit.id.partition("#")[2])
    copied: dict[str, list[JsonValue]] = {}
    items = dict.fromkeys((v.source.partition("#")[2], "/".join(v.path.split("/")[:3])) for v in unit.inherited)
    for source, item in items:
        _, key, *index = item.split("/")
        if index:
            copied.setdefault(unescape(key), []).append(graph.resolve(source + item))
    if not copied or not isinstance(node, dict):
        return node
    copy = dict(node)
    for key, values in copied.items():
        own = copy.get(key, [])
        copy[key] = [*values, *(own if isinstance(own, list) else [own])]
    return copy


def find_owners(graph: UnitGraph, segments: Sequence[Segment]) -> list[NodeId | None]:
    """Each segment's owning operation: its unit when that unit is an operation, so a leaf names the operation whose
    /paths/<path>/<method> subtree holds it, and None when it lies outside every such subtree."""
    operations = {unit.id for unit in graph.units if unit.type == "operation"}
    return [segment.units[0] if segment.units[0] in operations else None for segment in segments]


def normalize_path(document: JsonValue, pointer: str) -> str:
    """The RFC 9535 Normalized Path of the node an RFC 6901 pointer names: $, then each step in brackets, a member
    name single-quoted and escaped, an array index bare. The document tells an index from a member named by digits."""
    steps = ["$"]
    node = document
    for token in pointer.split("/")[1:]:
        steps.append(f"[{token}]" if isinstance(node, list) else f"['{unescape(token).translate(_NAME_ESCAPES)}']")
        node = resolve(node, f"/{token}")
    return "".join(steps)
