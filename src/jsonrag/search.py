"""Direct search: a keyword, a JSONPath and filters over the leaf table, each hit a pruned tree.

The JSONPath runs over a reference-transparent view of the document (the revisit rule of the renders, followed lazily so
that a path pays only for the nodes it visits). The matches of every argument are grouped by the unit that encloses
them, and a unit is a hit when each argument has a match in it. The family's facts come from the unit graph and the
mapping through the arguments of `Searcher`; nothing here names a key of any family.
"""

from bisect import bisect_left
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import NamedTuple

from pydantic import JsonValue

from jsonrag.aggregate import Aggregation, summarise
from jsonrag.contracts import UnitRecord
from jsonrag.leaf_table import CANDIDATES, LeafTable, Match, TableSet, list_closest
from jsonrag.matching import split_words
from jsonrag.moments import read_moment
from jsonrag.pointers import is_within, resolve
from jsonrag.search_arguments import (
    AggregateArguments,
    Filter,
    SearchArguments,
    SearchRefused,
    Selection,
    read_arguments,
)
from jsonrag.search_pruner import Pruner
from jsonrag.search_view import find_pointers
from jsonrag.serialise import write
from jsonrag.tokens import count_tokens

SQLITE_INTEGERS = range(-(2**63), 2**63)


@dataclass(frozen=True)
class SearchHit:
    """A unit with what matched in it, as a pruned tree. `pointer` is the unit's root, where the tree starts; `matches`
    are the matched pointers, complete whatever the tree shows; `reached_by` is None for a hit in a primary unit and
    otherwise the primary units that reach the hit's unit through reference edges, and those that inherit the item the
    hit is at or in."""

    pointer: str
    matches: tuple[str, ...]
    text: str
    tokens: int
    value: JsonValue
    is_pruned: bool
    reached_by: tuple[str, ...] | None
    score: float | None


@dataclass(frozen=True)
class Source:
    """What search reads of one document: its units and primary units in document order, the header a unit's text is
    written under, which pointers a `within` may name, and the primary units that reach the nodes a hit matched
    (None for a supplied value, which has no units)."""

    document: JsonValue
    table: LeafTable
    units: Mapping[str, UnitRecord]
    primary: Sequence[str]
    name_maps: frozenset[str]
    write_header: Callable[[str], str]
    locate: Callable[[str], str]
    reach: Callable[[Sequence[str]], tuple[str, ...]] | None
    name: str = ""  # the document's, in a set: its hits show their references as `<document>#<pointer>`


def list_prefixes(pointer: str) -> list[str]:
    """The pointer and every pointer above it, the root first."""
    return [pointer[:position] for position, char in enumerate(pointer) if char == "/"] + [pointer]


def map_inheriting(
    units: Mapping[str, UnitRecord], primary: Sequence[str], *, outside_units: bool = False
) -> dict[str, list[str]]:
    """The primary units that inherit each item, by the item's pointer: the source of an inherited value plus the first
    two segments of its path (the key and the item's index, which is what a unit overrides or inherits whole).
    With outside_units, only the items held outside every unit."""
    inheriting: dict[str, list[str]] = {}
    for pointer in primary:
        for value in units[pointer].inherited:
            source = value.source.partition("#")[2]
            if not outside_units or source not in units:
                inheriting.setdefault(source + "/".join(value.path.split("/")[:3]), []).append(pointer)
    return inheriting


def make_reach(units: Mapping[str, UnitRecord], primary: Sequence[str]) -> Callable[[Sequence[str]], tuple[str, ...]]:
    """The function that gives, for the pointers a hit matched, the primary units that reach any of them through
    reference edges, directly or through other nodes, in document order.

    The walk goes backwards from the edges that land on or around a match: an edge is a pointer to the node that holds
    the reference (the unit's own plus the edge's path) and the node it names. What an edge's holder belongs to is a
    primary unit around it, an edge that lands on a node around it, or a primary unit that inherits it (a path's
    parameters are its operations' own). A match at or inside an item a primary unit inherits is reached by that unit.
    """
    owners = frozenset(primary)
    landings: list[tuple[str, str]] = []
    inherited: dict[str, list[str]] = {}
    inheriting = map_inheriting(units, primary)
    for pointer, unit in units.items():
        landings += [
            (edge.target.partition("#")[2], pointer + (edge.path or ""))
            for edge in unit.edges
            if edge.type == "ref" and edge.target is not None
        ]
        if pointer in owners:
            for value in unit.inherited:
                source = value.source.partition("#")[2]
                inherited.setdefault(source + value.path, []).append(pointer)
    landings.sort()
    targets = [target for target, _ in landings]
    by_target: dict[str, list[str]] = {}
    for target, site in landings:
        by_target.setdefault(target, []).append(site)

    def reach_all(pointers: Sequence[str]) -> tuple[str, ...]:
        queue: deque[str] = deque()
        found: set[str] = set()
        for pointer in pointers:
            found.update(unit for above in list_prefixes(pointer) for unit in inheriting.get(above, ()))
            queue.extend(
                site for _, site in landings[bisect_left(targets, f"{pointer}/") : bisect_left(targets, f"{pointer}0")]
            )
            queue.extend(site for above in list_prefixes(pointer) for site in by_target.get(above, ()))
        visited: set[str] = set()
        while queue:
            site = queue.popleft()
            if site in visited:
                continue
            visited.add(site)
            found.update(inherited.get(site, ()))
            for above in list_prefixes(site):
                if above in owners:
                    found.add(above)
                queue.extend(by_target.get(above, ()))
        return tuple(unit for unit in primary if unit in found)

    return reach_all


class Selected(NamedTuple):
    """A unit a search selected: the matches in it, in document order, and its best keyword score."""

    unit: str
    matches: list[Match]
    score: float


class Searcher:
    def __init__(self, source: Source, vocabulary: LeafTable | TableSet | None = None) -> None:
        """`vocabulary` is what the arguments are checked against: the source's table, or for one document of a set the
        tables of them all, since a key or value another document holds is a valid argument that matches nothing here."""
        self.source = source
        self.table = source.table
        self.vocabulary = vocabulary or source.table
        # The primary units under each unit that holds some, in document order.
        self.holds: dict[str, list[str]] = {}
        for pointer in source.primary:
            parent = source.units[pointer].parent
            while parent is not None:
                self.holds.setdefault(parent.partition("#")[2], []).append(pointer)
                parent = source.units[parent.partition("#")[2]].parent
        self.primary = frozenset(source.primary)
        # What a match outside every unit may belong to: the units no other unit encloses, sorted so that those under a
        # node are a slice, and the primary units that inherit an item held outside every unit, by the item's pointer.
        self.outermost = sorted(pointer for pointer, unit in source.units.items() if unit.parent is None)
        self.inheriting = map_inheriting(source.units, source.primary, outside_units=True)
        self.is_value = not source.units
        self.options = self.vocabulary.read_options()
        self.keys = {*self.options.declared, *self.options.keys, *self.vocabulary.addresses, *self.vocabulary.names}
        # The units each unit links to and is linked from, by the edges the mapping's links wrote.
        self.linked_from: dict[str, list[str]] = {}
        self.links_to: dict[str, list[str]] = {}
        for pointer, unit in source.units.items():
            for edge in unit.edges:
                if edge.type == "name" and edge.target is not None:
                    target = edge.target.partition("#")[2]
                    self.linked_from.setdefault(pointer, []).append(target)
                    self.links_to.setdefault(target, []).append(pointer)
        self.datatypes = {datatype for found in self.options.datatypes.values() for datatype in found}

    def search(self, arguments: SearchArguments) -> list[SearchHit]:
        if arguments.sort == "name" and self.is_value:
            raise SearchRefused("sort: name is not available over a supplied value, which has no units")
        hits = self.select(arguments)
        order = arguments.sort or ("relevance" if arguments.keyword is not None else "document")
        if order == "relevance":
            hits.sort(key=lambda hit: (-hit.score, hit.matches[0].id))
        elif order == "name":
            hits.sort(key=lambda hit: (self.source.units[hit.unit].display_name, hit.matches[0].id))
        else:
            hits.sort(key=lambda hit: hit.matches[0].id)
        return [
            self._write_hit(hit.unit, hit.matches, hit.score if arguments.keyword is not None else None)
            for hit in hits[: arguments.limit]
        ]

    def aggregate(self, arguments: AggregateArguments) -> Aggregation:
        """The summary of a value over the units a search of the same arguments would return without its limit."""
        self.check_keys(arguments)
        return summarise(
            self.table.read_values,
            self.select_units(arguments),
            arguments.value,
            arguments.group,
            arguments.percentiles,
            arguments.group_by,
        )

    def select_units(self, arguments: Selection) -> list[str]:
        """The units `select` finds. A match in no unit is on the document's root, which is no unit: `search` shows it
        there, and an aggregation counts units only."""
        return [hit.unit for hit in self.select(arguments) if hit.unit in self.source.units]

    def check_keys(self, arguments: AggregateArguments) -> None:
        """Raises SearchRefused for a value or a group that is not a key of search options, and for a group_by over a
        group that holds no date."""
        for name, key in (("value", arguments.value), ("group", arguments.group)):
            if key is not None:
                self._check_key(name, key)
        if arguments.group_by is not None and not self.vocabulary.is_datetime(str(arguments.group)):
            raise SearchRefused(
                f"group_by: {arguments.group!r} is not a datetime place, so it has no days, months or years"
            )

    def select(self, arguments: Selection) -> list[Selected]:
        """The units every argument given has a match in, each with its matches and best keyword score, in no order. With
        no argument that selects, every primary unit inside `within`."""
        words = split_words(arguments.keyword) if arguments.keyword is not None else None
        if words is not None and not words:
            raise SearchRefused(f"keyword: {arguments.keyword!r} holds no words once split")
        within = self._locate_within(arguments.within)
        found: list[list[Match]] = []
        if words:
            found.append(self.table.find_keyword(words, arguments.scope))
        if arguments.jsonpath is not None:
            found.append(self._find_path(arguments.jsonpath))
        found += self._find_filters(arguments.filters)
        exact = len(found)
        for name, pointer, index in (
            ("links_to", arguments.links_to, self.links_to),
            ("linked_from", arguments.linked_from, self.linked_from),
        ):
            if pointer is not None:
                found.append(self._find_linked(name, pointer, index))
        found = [[m for m in matches if within is None or is_within(m.pointer, within)] for matches in found]
        if not found:
            rows = self.table.rows
            return [
                Selected(unit, [Match(rows[unit][0], unit, unit)], 0.0)
                for unit in self.source.primary
                if within is None or is_within(unit, within)
            ]
        return self._collect(found, exact)

    def _locate_within(self, within: str | None) -> str | None:
        try:
            return None if within is None else self.source.locate(within)
        except ValueError as error:
            raise SearchRefused(f"within: {error}") from error

    def _find_linked(self, name: str, pointer: str, index: dict[str, list[str]]) -> list[Match]:
        """The units that the unit around the pointer is linked with, by the index of one direction."""
        try:
            located = self.source.locate(pointer)
        except ValueError as error:
            raise SearchRefused(f"{name}: {error}") from error
        rows = self.table.rows
        linked = dict.fromkeys(index.get(rows[located][1], ()))
        return sorted((Match(rows[other][0], other, other) for other in linked), key=lambda m: m.id)

    def _find_path(self, path: str) -> list[Match]:
        pointers = find_pointers(
            self.source.document, path, name_maps=self.source.name_maps, units=frozenset(self.source.units)
        )
        rows = self.table.rows
        return sorted((Match(rows[pointer][0], pointer, rows[pointer][1]) for pointer in pointers), key=lambda m: m.id)

    def _find_filters(self, filters: Sequence[Filter]) -> list[list[Match]]:
        """One list of matches per condition, the datatypes asked of one key being one condition: they meet in one node."""
        conditions: list[list[Match]] = []
        by_key: dict[str, list[str]] = {}
        for position, condition in enumerate(filters):
            self._check_filter(position, condition)
            if condition.datatype is not None and condition.key is not None:
                by_key.setdefault(condition.key, []).append(condition.datatype)
            elif condition.datatype is not None:
                conditions.append(self.table.find_datatypes(None, [condition.datatype]))
            else:
                conditions.append(self.table.find_filter(condition))
        return [*conditions, *(self.table.find_datatypes(key, datatypes) for key, datatypes in by_key.items())]

    def _check_key(self, name: str, key: str) -> None:
        if key not in self.keys:
            raise SearchRefused(
                f"{name}: {key!r} is not a key of search options; the closest are {list_closest(key, self.keys)}"
            )

    def _check_filter(self, position: int, condition: Filter) -> None:
        name = f"filters[{position}]"
        if condition.datatype is not None and self.is_value:
            raise SearchRefused(f"{name}.datatype: a supplied value has no datatypes")
        if condition.key is not None:
            self._check_key(f"{name}.key", condition.key)
        if condition.datatype is not None and condition.datatype not in self.datatypes:
            raise SearchRefused(
                f"{name}.datatype: {condition.datatype!r} is not a datatype of search options; "
                f"the closest are {list_closest(condition.datatype, self.datatypes)}"
            )
        bounds = condition.range
        if bounds and condition.key is not None and self.vocabulary.is_datetime(condition.key):
            for argument, bound in (("range.min", bounds.min), ("range.max", bounds.max)):
                if bound is not None and (not isinstance(bound, str) or read_moment(bound) is None):
                    raise SearchRefused(
                        f"{name}.{argument}: {bound!r} is not an ISO 8601 date or time, which the datetime key "
                        f"{condition.key!r} takes"
                    )
        for argument, number in (
            ("equals", condition.equals),
            *(("in", value) for value in condition.in_ or []),
            ("range.min", bounds and bounds.min),
            ("range.max", bounds and bounds.max),
        ):
            if isinstance(number, int) and not isinstance(number, bool) and number not in SQLITE_INTEGERS:
                raise SearchRefused(
                    f"{name}.{argument}: {number} is outside the signed 64-bit integers the table holds"
                )
        wanted = [condition.equals] if condition.equals is not None else condition.in_ or []
        absent = [value for value in wanted if not self.vocabulary.occurs(str(condition.key), value)]
        if absent:
            frequent = self.vocabulary.count_values(str(condition.key))[:CANDIDATES]
            closest = list_closest(" ".join(map(str, absent)), [value for value, _ in frequent])
            raise SearchRefused(
                f"{name}.{'equals' if condition.equals is not None else 'in'}: {absent!r} does not occur for the key "
                f"{condition.key!r}; the closest values that do are {closest}"
            )

    def _collect(self, found: list[list[Match]], exact: int) -> list[Selected]:
        """The units that every argument has a match in, each with its matches in document order and its best keyword
        score. A match on the root of a unit that holds primary units counts in each of them, the document's root
        excepted; the links, which are the arguments from `exact` on, name their units and are not counted so."""
        by_unit: dict[str, dict[int, dict[str, Match]]] = {}
        for argument, matches in enumerate(found):
            for match in matches:
                units = self.holds.get(match.pointer) if match.pointer and argument < exact else None
                if units is None and match.pointer and argument < exact and match.unit not in self.source.units:
                    match, units = self._claim(match)
                for unit in units or [match.unit]:
                    by_unit.setdefault(unit, {}).setdefault(argument, {}).setdefault(match.pointer, match)
        return [
            Selected(
                unit,
                sorted({m.pointer: m for matches in arguments.values() for m in matches.values()}.values()),
                max((m.score for m in arguments.get(0, {}).values()), default=0.0),
            )
            for unit, arguments in by_unit.items()
            if len(arguments) == len(found)
        ]

    def _claim(self, match: Match) -> tuple[Match, list[str]]:
        """The units a match outside every unit belongs to. A node that holds exactly one outermost unit belongs to it,
        the match reported at its root, only when that unit is primary; a node at or in an item that primary units
        inherit belongs to them. Any other, and the document's root, stays outside every unit and is shown at the
        document's root."""
        held = self.outermost[
            bisect_left(self.outermost, f"{match.pointer}/") : bisect_left(self.outermost, f"{match.pointer}0")
        ]
        if len(held) == 1 and held[0] in self.primary:
            return Match(self.table.rows[held[0]][0], held[0], held[0], match.score), held
        owners = [unit for above in list_prefixes(match.pointer) for unit in self.inheriting.get(above, ())]
        return match, list(dict.fromkeys(owners))

    def _write_hit(self, unit: str, matches: list[Match], score: float | None) -> SearchHit:
        targets = [match.pointer if is_within(match.pointer, unit) else unit for match in matches]
        pruner = Pruner(self.source.document, unit, self.source.write_header(unit), self.source.name)
        tree, header, is_pruned = pruner.prune(list(dict.fromkeys(targets)))
        text = f"{header}\n{write(tree)}" if header else write(tree)
        return SearchHit(
            pointer=unit,
            matches=tuple(match.pointer for match in matches),
            text=text,
            tokens=count_tokens(text),
            value=tree,
            is_pruned=is_pruned,
            reached_by=None
            if self.source.reach is None or unit in self.primary
            else self.source.reach([match.pointer for match in matches]),
            score=score,
        )


def search_value(
    value: JsonValue,
    keyword: str | None = None,
    *,
    scope: str = "both",
    jsonpath: str | None = None,
    filters: Sequence[Mapping[str, JsonValue]] = (),
    within: str | None = None,
    sort: str | None = None,
    limit: int = 10,
) -> list[SearchHit]:
    """Search over any JSON value, such as a result's value, as one unit: the answer is one pruned tree from its root or
    an empty list. Pointers are into the value, markers already in it are data, and a datatype filter and the sort by
    name are refused."""

    def locate(pointer: str) -> str:
        try:
            resolve(value, pointer)
        except LookupError as error:
            raise ValueError(f"pointer {pointer!r} names no node of the value: {error}") from error
        return pointer

    source = Source(value, LeafTable(value), {}, (), frozenset(), lambda _: "", locate, None)
    arguments = read_arguments(keyword, scope, jsonpath, filters, None, None, within, sort, limit)
    return Searcher(source).search(arguments)
