"""The card's filter at F = on: section 2.1's rule tier pulls an extracted filter out of the query text (HTTP method
words, tag names, enum values present in the index, path fragments) and narrows the candidate set before any
retriever ranks it."""

import json
import re
from bisect import bisect_left
from collections.abc import Mapping, Sequence
from typing import NamedTuple

from jsonrag_eval.queries import Operation
from jsonrag_eval.scoring import counts_for

from jsonrag.contracts import Hit, Leaf, UnitGraph
from jsonrag.pointers import unescape
from jsonrag.provisional import Constraint
from p1_retrieval.constraints import admits

_TAG = re.compile(r"/tags/\d+")
_ENUM = re.compile(r"/enum/\d+$")
_PATH_LIKE = re.compile(r"\S*/\S*")
_NAMED_KEYS = ("method", "tag", "enum")


class Selection(NamedTuple):
    """One query's filter record: what was extracted, the candidates the retriever ranks, and whether the extracted
    filter left no candidate of an operation, so the query was rerun over every candidate without it."""

    extracted: tuple[Constraint, ...]
    candidates: tuple[int, ...]
    is_rerun: bool


class RuleFilter:
    """The filter over one query scope: its documents' unit graphs and the hits of the candidates retrieval ranks,
    hit i being candidate i. A candidate passes when any operation its covered pointers attribute to (the scorer's
    rule) passes; one that attributes to none is never excluded.

    An operation's filterable values: its method and path, read from its pointer /paths/<path>/<method>, since the
    adapter keeps no leaf for either; its tags; and the enum values of its own record and of the path-level values
    it inherits. Extraction names only values some operation of the scope holds."""

    def __init__(self, graphs: Sequence[UnitGraph], hits: Sequence[Hit]) -> None:
        self._operations: dict[Operation, dict[str, tuple[Leaf, ...]]] = {}
        roots: dict[str, dict[str, Operation]] = {}
        for graph in graphs:
            for unit in graph.units:
                if unit.type != "operation":
                    continue
                root = unit.id.partition("#")[2]
                _, escaped, method = root.rsplit("/", 2)
                path = unescape(escaped)
                operation = Operation(graph.document, method.upper(), path)
                roots.setdefault(graph.document, {})[root] = operation
                inherited = ((value.path, value.value) for value in unit.inherited if value.leaf_class == "F")
                self._operations[operation] = {
                    "method": (operation.method,),
                    # Every suffix at a segment boundary, so a prefix constraint finds a fragment anywhere in the path.
                    "path": tuple(path[end:] for end, char in enumerate(path) if char == "/") or (path,),
                    "tag": tuple(value for key, value in unit.filterable.items() if _TAG.fullmatch(key)),
                    "enum": tuple(value for key, value in (*unit.filterable.items(), *inherited) if _ENUM.search(key)),
                }
        ordered = {document: sorted(document_roots) for document, document_roots in roots.items()}
        self._attributed = [_attribute(hit, roots.get(hit.document, {}), ordered.get(hit.document, [])) for hit in hits]
        held = dict.fromkeys(
            (key, type(value), value)
            for filterable in self._operations.values()
            for key in _NAMED_KEYS
            for value in filterable[key]
            if isinstance(value, str | int | float | bool)
        )
        self._names: list[tuple[Constraint, re.Pattern[str]]] = []
        for key, _, value in held:
            text = value if isinstance(value, str) else json.dumps(value)
            if re.search(r"\w", text):
                pattern = re.compile(rf"(?<![\w/-]){re.escape(text)}(?![\w/-])", re.IGNORECASE)
                self._names.append((Constraint(key=key, value=value), pattern))

    def extract(self, query: str) -> list[Constraint]:
        """Each held method, tag or enum value the query names, ignoring case, as a whole token: neither side touches
        a word character, "/" or "-". Then each path-like token (one holding "/"), stripped of quotes and punctuation
        and read with one leading slash, that some operation's path contains at segment boundaries, as written."""
        named = [constraint for constraint, pattern in self._names if pattern.search(query)]
        fragments = dict.fromkeys("/" + token.strip("\"'`()[]<>,.;:!?/") for token in _PATH_LIKE.findall(query))
        paths = [Constraint(key="path", value=fragment, match="prefix") for fragment in fragments if fragment != "/"]
        return [
            *named,
            *(c for c in paths if any(admits(values, (c,)) for values in self._operations.values())),
        ]

    def admits(self, filterable: Mapping[str, tuple[Leaf, ...]], constraints: Sequence[Constraint]) -> bool:
        return admits(filterable, constraints)

    def select(self, query: str) -> Selection:
        """The candidates for the query, filter first: the retriever ranks these and is given no constraint. When no
        candidate attributing to an operation passes, the query is rerun over every candidate and flagged; the
        candidates that attribute to no operation are not counted, since the filter never judges them."""
        extracted = tuple(self.extract(query))
        everything = tuple(range(len(self._attributed)))
        if not extracted:
            return Selection(extracted, everything, is_rerun=False)
        passing = {operation for operation, values in self._operations.items() if self.admits(values, extracted)}
        kept = tuple(i for i, operations in enumerate(self._attributed) if not operations or operations & passing)
        if any(self._attributed[i] for i in kept):
            return Selection(extracted, kept, is_rerun=False)
        return Selection(extracted, everything, is_rerun=True)


def _attribute(hit: Hit, roots: Mapping[str, Operation], ordered: Sequence[str]) -> frozenset[Operation]:
    """The operations the hit counts for. counts_for decides; the lookups only spare testing every operation of a
    large document against every leaf, since a pointer overlaps an operation only at one of its own prefixes or at
    a root under it ("0" follows "/", so the roots under it sort between pointer/ and pointer0)."""
    near: set[Operation] = set()
    for pointer in hit.pointers:
        prefixes = (pointer[:end] for end, char in enumerate(pointer) if char == "/")
        near.update(roots[prefix] for prefix in (*prefixes, pointer) if prefix in roots)
        under = ordered[bisect_left(ordered, pointer + "/") : bisect_left(ordered, pointer + "0")]
        near.update(roots[root] for root in under)
    return frozenset(operation for operation in near if counts_for(hit, operation))
