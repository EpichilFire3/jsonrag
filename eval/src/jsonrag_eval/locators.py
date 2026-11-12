"""Shared locator helpers: the minimal set of JSON Pointers a hit covers, for every producer, so the scorer reads
one shape and attribution cannot drift per producer.

A pointer is in the minimal set when its whole subtree is covered and its parent's is not. The deepest node
containing a hit is not minimal: for a window straddling two operations it is /paths, which overlaps every
operation of the document.
"""
import json
from bisect import bisect_left, bisect_right

from pydantic import JsonValue

from jsonrag.contracts import Segment, UnitGraph, UnitRecord


def escape(token: str) -> str:
    """One RFC 6901 reference token. ~ goes first, so the ~1 that encodes / is not escaped again."""
    return token.replace("~", "~0").replace("/", "~1")


class MinifiedText:
    """A document as minified JSON with the span of every leaf (a scalar or an empty container), so a window cut
    from the text maps to the pointers it covers."""

    def __init__(self, document: JsonValue) -> None:
        self._parts: list[str] = []
        self._size = 0
        # Per node, in document order: pointer, parent (-1 for the root) and the range of its leaves.
        self._pointers: list[str] = []
        self._parents: list[int] = []
        self._first: list[int] = []
        self._stop: list[int] = []
        # Per leaf, in document order: its text span and its node.
        self._starts: list[int] = []
        self._ends: list[int] = []
        self._nodes: list[int] = []
        self._walk(document, "", -1)
        self.text = "".join(self._parts)

    def _emit(self, text: str) -> None:
        self._parts.append(text)
        self._size += len(text)

    def _walk(self, node: JsonValue, pointer: str, parent: int) -> None:
        index = len(self._pointers)
        self._pointers.append(pointer)
        self._parents.append(parent)
        self._first.append(len(self._starts))
        self._stop.append(0)
        if isinstance(node, dict) and node:
            self._emit("{")
            for position, (key, value) in enumerate(node.items()):
                self._emit(("," if position else "") + json.dumps(key, ensure_ascii=False) + ":")
                self._walk(value, f"{pointer}/{escape(key)}", index)
            self._emit("}")
        elif isinstance(node, list) and node:
            self._emit("[")
            for position, value in enumerate(node):
                self._emit("," if position else "")
                self._walk(value, f"{pointer}/{position}", index)
            self._emit("]")
        else:
            self._starts.append(self._size)
            self._emit(json.dumps(node, ensure_ascii=False))
            self._ends.append(self._size)
            self._nodes.append(index)
        self._stop[index] = len(self._starts)

    def locate(self, start: int, end: int) -> tuple[str, ...]:
        """The minimal pointers covering every leaf that text[start:end] touches, a leaf cut by either end
        included."""
        first, stop = bisect_right(self._ends, start), bisect_left(self._starts, end)
        pointers = []
        leaf = first
        while leaf < stop:
            node = self._nodes[leaf]
            while (parent := self._parents[node]) >= 0 and first <= self._first[parent] and self._stop[parent] <= stop:
                node = parent
            pointers.append(self._pointers[node])
            leaf = self._stop[node]
        return tuple(pointers)


def locate_chunk(chunk: JsonValue, document: JsonValue) -> tuple[str, ...]:
    """The minimal pointers a recursive-json chunk covers. RecursiveJsonSplitter re-nests a chunk's content under
    the document's own keys from the root, a list as an object keyed by index (convert_lists), so its key paths
    are the document's pointers."""
    return tuple(_cover(chunk, document, "")[0])


def _cover(chunk: JsonValue, node: JsonValue, pointer: str) -> tuple[list[str], bool]:
    """The minimal pointers under pointer that chunk covers, and whether it covers all of node."""
    if chunk == node:
        return [pointer], True
    if isinstance(node, list):
        node = {str(position): value for position, value in enumerate(node)}
    if not isinstance(chunk, dict) or not isinstance(node, dict) or not chunk.keys() <= node.keys():
        raise ValueError(f"the chunk's content under {pointer or 'the root'} is not in the document")
    pointers: list[str] = []
    whole = len(chunk) == len(node)
    for key, part in chunk.items():
        covered, complete = _cover(part, node[key], f"{pointer}/{escape(key)}")
        pointers += covered
        whole = whole and complete
    return ([pointer], True) if whole else (pointers, False)


def _list_leaves(unit: UnitRecord) -> list[str]:
    """A unit's own leaves as pointers: its values, and the references that became its edges."""
    root = unit.id.partition("#")[2]
    refs = (edge.path for edge in unit.edges if edge.path is not None)
    return [root + path for path in (*unit.filterable, *unit.text, *unit.other, *refs)]


def _count(leaves: list[str], pointer: str) -> int:
    """Pointers in a sorted list at or under pointer. "0" follows "/", so those under it sort between pointer/
    and pointer0."""
    at = bisect_left(leaves, pointer)
    return (leaves[at : at + 1] == [pointer]) + bisect_left(leaves, pointer + "0") - bisect_left(leaves, pointer + "/")


class SegmentLocator:
    """The pointers a segment's member units cover, against one unit graph: their own leaves, not those of the
    units nested in them, and the source leaves of their inherited values, which a text builder copies in (an
    operation's path-level parameters). The graph holds every leaf of its document once, so a node is covered
    whole when the segment holds as many leaves under it as the graph does."""

    def __init__(self, graph: UnitGraph) -> None:
        self._units = {unit.id: unit for unit in graph.units}
        self._leaves = sorted(leaf for unit in graph.units for leaf in _list_leaves(unit))

    def locate(self, segment: Segment) -> tuple[str, ...]:
        if segment.leaf is not None:
            covered = [segment.units[0].partition("#")[2] + segment.leaf]
        else:
            units = [self._units[unit_id] for unit_id in segment.units]
            inherited = (value.source.partition("#")[2] + value.path for unit in units for value in unit.inherited)
            # A set: a member path item holds as its own the leaves its operations inherit.
            covered = sorted({*(leaf for unit in units for leaf in _list_leaves(unit)), *inherited})
        pointers: list[str] = []
        for leaf in covered:
            if pointers and (leaf == pointers[-1] or leaf.startswith(pointers[-1] + "/")):
                continue
            prefixes = (*(leaf[:end] for end, char in enumerate(leaf) if char == "/"), leaf)
            pointers.append(next(p for p in prefixes if _count(covered, p) == _count(self._leaves, p)))
        return tuple(pointers)
