"""The documents a retriever holds, as one: a single document under its own pointers, or a set under `<document>#<pointer>`.

Everything a retriever answers by pointer goes through here, so that the rest of the core reads one document at a time. A
document alone has the ids it always had; in a set the id of a node is its document's name, a `#` and its pointer, and
what a call returns carries the same form.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from functools import cached_property

from pydantic import JsonValue

from jsonrag import pointers
from jsonrag.aggregate import Aggregation, summarise
from jsonrag.contracts import Diagnostic, UnitGraph, UnitRecord
from jsonrag.leaf_table import Cell, LeafTable, ListedValues, SearchOptions, TableSet, list_closest
from jsonrag.render import REST, Renderer, Result, Stub
from jsonrag.search import Searcher, SearchHit, Source, find_pointers, make_reach
from jsonrag.search_arguments import AggregateArguments, SearchArguments, SearchRefused, Selection
from jsonrag.validation import CoercionDiagnostic, SkippedDocument


@dataclass(frozen=True, eq=False)
class Part:
    """One document of the retriever, built."""

    name: str
    document: JsonValue
    graph: UnitGraph
    diagnostics: list[Diagnostic]
    renderer: Renderer
    primary: list[str]
    declared: list[tuple[str, str, str]]
    table: LeafTable
    card: str

    def locate(self, pointer: str, given: str | None = None) -> str:
        """The RFC 6901 pointer, a `$ref`'s `#` fragment read as one, checked to name a node of the document. In a set
        `given` is the id the caller wrote, which an error quotes with the document it looked in."""
        located = pointers.read_pointer(pointer)
        try:
            pointers.resolve(self.document, located)
        except LookupError as error:
            omitted = next(
                (
                    entry
                    for entry in self.diagnostics
                    if isinstance(entry, CoercionDiagnostic)
                    and entry.coerced == "omitted"
                    and located.startswith(entry.pointer)
                    and located[len(entry.pointer) :][:1] in ("", "/")
                ),
                None,
            )
            reason = (
                f"{omitted.pointer} was omitted by {omitted.code.split('.')[0]}: {omitted.message}"
                if omitted
                else str(error)
            )
            where = "the document" if given is None else f"the document {self.name!r}"
            raise ValueError(
                f"pointer {pointer if given is None else given!r} names no node of {where}: {reason}"
            ) from error
        return located


class DocumentSet:
    """The parts of a retriever. `is_set` is False for the one document of a call that gave one, which keeps its plain
    pointers; a call that gave a list, or a stream of several documents, is a set even when one document is left."""

    def __init__(self, parts: Sequence[Part], skipped: Sequence[SkippedDocument], *, is_set: bool) -> None:
        self.parts = parts
        self.skipped = tuple(skipped)
        self.is_set = is_set
        self._by_name = {part.name: part for part in parts}
        self.units: dict[str, UnitRecord] = {
            self.compose(part, pointer): unit for part in parts for pointer, unit in part.renderer.units.items()
        }
        self.primary = [self.compose(part, pointer) for part in parts for pointer in part.primary]
        self.declared = [
            (name, value, self.compose(part, pointer)) for part in parts for name, value, pointer in part.declared
        ]
        self._tables = TableSet([part.table for part in parts])
        self.vocabulary = self._tables if is_set else parts[0].table
        self._searchers: dict[str, Searcher] = {}

    def compose(self, part: Part, pointer: str) -> str:
        return f"{part.name}#{pointer}" if self.is_set else pointer

    @cached_property
    def rest_ids(self) -> list[str]:
        """The ids of the rest-of-document units, one for each document that has one: its root."""
        return [self.compose(part, REST) for part in self.parts if part.renderer.find_rest() is not None]

    def display_name(self, pointer: str) -> str:
        """The name of a primary unit or rest-of-document unit."""
        part, local = self.read_id(pointer)
        return part.renderer.display_name(local)

    def read_id(self, text: str) -> tuple[Part, str]:
        """The part and the RFC 6901 pointer an id names, without checking that the node exists. Raises ValueError for
        a pointer of a set that has no document name, one whose document the set does not hold, and a skipped one."""
        if not self.is_set:
            return self.parts[0], pointers.read_pointer(text)
        skipped = {entry.name: entry for entry in self.skipped}
        name = max(
            (known for known in (*self._by_name, *skipped) if text.startswith(f"{known}#")), key=len, default=None
        )
        form = "a pointer into a set is <document>#<pointer>"
        if name is None:
            head, found, _ = text.partition("#")
            if not found or not head or head.startswith("/"):
                raise ValueError(f"{form}; {text!r} names no document")
            closest = list_closest(head, self._by_name)
            raise ValueError(f"{form}; the set holds no document named {head!r}; the closest names are {closest}")
        if name in self._by_name:
            return self._by_name[name], text[len(name) + 1 :]
        raise ValueError(
            f"{form}; the document {name!r} was skipped: it holds {skipped[name].found!r} where the mapping looks, "
            "which it does not recognise"
        )

    def read_pointer(self, text: str) -> str:
        """The id the text names, in its canonical form."""
        part, pointer = self.read_id(text)
        return self.compose(part, pointer)

    def locate(self, text: str) -> tuple[Part, str]:
        """The part and the pointer of an id that names a node. Raises ValueError for any other."""
        part, pointer = self.read_id(text)
        return part, part.locate(pointer, text if self.is_set else None)

    def wrap(self, part: Part, result: Result) -> Result:
        """The result as the retriever returns it: its pointer carries the document. The part's renderer has written
        the references of its text and its closed references the same way."""
        return replace(result, pointer=self.compose(part, result.pointer)) if self.is_set else result

    def get(self, pointer: str) -> Result:
        part, local = self.read_id(pointer)
        return self.wrap(part, part.renderer.get(local))

    def share(self, pointer: str, tokens: int) -> Result | None:
        part, local = self.read_id(pointer)
        result = part.renderer.share(local, tokens)
        return None if result is None else self.wrap(part, result)

    def listed(self, pointer: str) -> Result:
        part, local = self.read_id(pointer)
        return self.wrap(part, part.renderer.listed(local))

    def share_listed(self, pointer: str, tokens: int) -> Result | None:
        part, local = self.read_id(pointer)
        result = part.renderer.share_listed(local, tokens)
        return None if result is None else self.wrap(part, result)

    def stub(self, pointer: str) -> Stub:
        part, local = self.read_id(pointer)
        return part.renderer.stub(local)

    def expand_component(self, pointer: str) -> Result:
        part, local = self.read_id(pointer)
        return self.wrap(part, part.renderer.expand_component(local))

    @cached_property
    def components(self) -> frozenset[str]:
        """The ids the document's references point at, which is what a $ref or an $omitted marker names."""
        found: set[str] = set()
        for part in self.parts:
            pending = [part.document]
            while pending:
                node = pending.pop()
                if isinstance(node, dict):
                    reference = node.get("$ref")
                    if isinstance(reference, str) and reference.startswith("#"):
                        found.add(self.compose(part, pointers.read_pointer(reference)))
                    pending.extend(node.values())
                elif isinstance(node, list):
                    pending.extend(node)
        return frozenset(found)

    def is_resolved(self, pointer: str) -> bool:
        part, local = self.read_id(pointer)
        return pointers.has_node(part.document, local)

    def resolve_bare(self, text: str) -> str | None:
        """The id of the node a pointer written without its document names in a set, when exactly one document has a
        node at it; None when none or several do, and for a pointer of a document alone."""
        pointer = pointers.read_pointer(text)
        if not self.is_set or not pointer.startswith("/"):
            return None
        holders = [part for part in self.parts if pointers.has_node(part.document, pointer)]
        return self.compose(holders[0], pointer) if len(holders) == 1 else None

    def _searcher(self, part: Part) -> Searcher:
        if part.name not in self._searchers:
            units = part.renderer.units
            source = Source(
                part.document,
                part.table,
                units,
                part.primary,
                part.renderer.name_maps,
                lambda unit: part.renderer.read(unit)[1],
                part.locate,
                make_reach(units, part.primary),
                part.renderer.name,
            )
            self._searchers[part.name] = Searcher(source, self.vocabulary if self.is_set else None)
        return self._searchers[part.name]

    @cached_property
    def options(self) -> SearchOptions:
        return self.vocabulary.read_options() if self.is_set else self._searcher(self.parts[0]).options

    @cached_property
    def keys(self) -> set[str]:
        return {*self.options.declared, *self.options.keys, *self.vocabulary.addresses, *self.vocabulary.names}

    def search(self, arguments: SearchArguments) -> list[SearchHit]:
        """The hits of every document in the order one document gives them, cut to the limit together. A keyword's
        relevance is its document's own, so documents of one set rank by scores that are not on one scale."""
        if not self.is_set:
            return self._searcher(self.parts[0]).search(arguments)
        chosen, arguments = self._narrow(arguments)
        found = [
            (position, rank, part, hit)
            for position, part in enumerate(self.parts)
            if part in chosen
            for rank, hit in enumerate(self._searcher(part).search(arguments))
        ]
        order = arguments.sort or ("relevance" if arguments.keyword is not None else "document")
        if order == "relevance":
            found.sort(key=lambda entry: (-(entry[3].score or 0.0), entry[0], entry[1]))
        elif order == "name":
            found.sort(key=lambda entry: (entry[2].renderer.units[entry[3].pointer].display_name, entry[0], entry[1]))
        return [self._compose_hit(part, hit) for _, _, part, hit in found[: arguments.limit]]

    def aggregate(self, arguments: AggregateArguments) -> Aggregation:
        """The aggregation over the units of every document that a search of the same arguments would return without a
        limit; a value's pointer, and the ids of the units, are in the form of the set."""
        if not self.is_set:
            return self._searcher(self.parts[0]).aggregate(arguments)
        self._searcher(self.parts[0]).check_keys(arguments)
        chosen, arguments = self._narrow(arguments)
        units = [self.compose(part, unit) for part in chosen for unit in self._searcher(part).select_units(arguments)]
        return summarise(
            self._read_cells, units, arguments.value, arguments.group, arguments.percentiles, arguments.group_by
        )

    def _narrow[S: Selection](self, arguments: S) -> tuple[list[Part], S]:
        """The documents a search of a set looks in and its arguments with the pointers it names read in their own
        document. `within`, `links_to` and `linked_from` each name one node, so a document is looked in only when all of
        them name it: the links a mapping declares never join two documents. When they name two, nothing is selected,
        but the other arguments are still checked, against the first document."""
        named: dict[str, tuple[Part, str]] = {}
        for name in ("within", "links_to", "linked_from"):
            if (text := getattr(arguments, name)) is not None:
                try:
                    named[name] = self.locate(text)
                except ValueError as error:
                    raise SearchRefused(f"{name}: {error}") from error
        local = arguments.model_copy(update={name: pointer for name, (_, pointer) in named.items()})
        documents = {part.name for part, _ in named.values()}
        if len(documents) > 1:
            self._searcher(self.parts[0]).select(arguments.model_copy(update=dict.fromkeys(named)))
            return [], local
        return [part for part in self.parts if not documents or part.name in documents], local

    def _read_cells(self, key: str) -> list[Cell]:
        """The scalars of a key in every document, in the form of the set and numbered in one order."""
        found = [
            cell._replace(pointer=self.compose(part, cell.pointer), unit=self.compose(part, cell.unit))
            for part, cells in zip(self.parts, self._tables.read_values(key), strict=True)
            for cell in cells
        ]
        return [cell._replace(id=position) for position, cell in enumerate(found)]

    def _compose_hit(self, part: Part, hit: SearchHit) -> SearchHit:
        return replace(
            hit,
            pointer=self.compose(part, hit.pointer),
            matches=tuple(self.compose(part, match) for match in hit.matches),
            reached_by=None if hit.reached_by is None else tuple(self.compose(part, unit) for unit in hit.reached_by),
        )

    def find_pointers(self, jsonpath: str) -> list[str]:
        return [
            self.compose(part, pointer)
            for part in self.parts
            for pointer in find_pointers(
                part.document, jsonpath, name_maps=part.renderer.name_maps, units=frozenset(part.renderer.units)
            )
        ]

    def list_values(self, key: str, prefix: str | None = None) -> ListedValues:
        if key not in self.keys:
            raise SearchRefused(
                f"key: {key!r} is not a key of search options; the closest are {list_closest(key, self.keys)}"
            )
        return self.vocabulary.list_values(key, prefix)
