"""Direct search: a keyword, a JSONPath and filters over the leaf table, each hit a pruned tree.

The JSONPath runs over a reference-transparent view of the document (the revisit rule of the renders, followed lazily so
that a path pays only for the nodes it visits). The matches of every argument are grouped by the unit that encloses
them, and a unit is a hit when each argument has a match in it. The family's facts come from the unit graph and the
mapping through the arguments of `Searcher`; nothing here names a key of any family.
"""

from bisect import bisect_left
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from jsonpath_rfc9535 import JSONPathEnvironment, JSONPathError, JSONPathNode, JSONPathRecursionError, _ast
from pydantic import JsonValue

from jsonrag.aggregate import Aggregation, summarise
from jsonrag.contracts import UnitRecord
from jsonrag.leaf_table import CANDIDATES, LeafTable, Match, TableSet, list_closest
from jsonrag.matching import split_words
from jsonrag.moments import read_moment
from jsonrag.pointers import escape, follow_references, is_within, read_reference, resolve, unescape
from jsonrag.render import CAP, NODE_CAP, Renderer, name_references, walk_breadth_first
from jsonrag.search_arguments import (
    AggregateArguments,
    Filter,
    SearchArguments,
    SearchRefused,
    Selection,
    read_arguments,
)
from jsonrag.serialise import write
from jsonrag.tokens import count_tokens, load_encoding

# A reference chain of the revisit rule can run past the library's default depth of 100 (Stripe's deepest is 77, and
# the nesting of the schemas it passes through adds to it). The abstract resolver reads the view's Mapping and Sequence.
ENVIRONMENT = JSONPathEnvironment(max_recursion_depth=900, composite_types="abstract")


SQLITE_INTEGERS = range(-(2**63), 2**63)


class _OverLimit(Exception):
    pass


class _View:
    """One evaluation's lazy reference-transparent view. It holds the nodes counted so far, which is what the limit is
    over, and the revisit sets of the units it has entered."""

    def __init__(self, document: JsonValue, name_maps: frozenset[str], units: frozenset[str]) -> None:
        self.document = document
        self.name_maps = name_maps
        self.units = units
        self.nodes = 0

    def count(self) -> None:
        self.nodes += 1
        if self.nodes > NODE_CAP:
            raise _OverLimit

    def wrap(
        self,
        value: JsonValue,
        pointer: str,
        seen: dict[str, str],
        trail: frozenset[str],
        *,
        is_via_ref: bool,
        is_name_map: bool = False,
    ) -> object:
        """The node as the view shows it. `seen` holds the targets this evaluation has followed in the unit, each with the
        site that followed it: reading that site again follows it again, and any other site is `$seen`. `trail` holds the
        ones on the way down. A unit root reached without a reference starts a revisit set of its own."""
        if not isinstance(value, dict | list):
            return value
        if not is_via_ref and pointer in self.units:
            seen = {}
        if isinstance(value, list):
            return _List(self, value, pointer, seen, trail, is_via_ref)
        reference = None if is_name_map else read_reference(self.document, value)
        if reference is None:
            return _Dict(self, value, pointer, seen, trail, is_via_ref, is_name_map=is_name_map)
        ref, target, node = reference
        if target in trail or seen.setdefault(target, pointer) != pointer:
            marker = {"$circular" if target in trail else "$seen": ref}
            return _Dict(self, marker, pointer, seen, trail, is_via_ref, is_marker=True)
        inlined = self.wrap(node, target, seen, trail | {target}, is_via_ref=True)
        if not isinstance(inlined, _Dict):
            return inlined
        siblings = {key: item for key, item in value.items() if key != "$ref"}
        return _Dict(self, siblings, pointer, seen, trail, is_via_ref, target=inlined)


class _Node:
    """`is_via_ref` is True below a reference: a unit root there starts no revisit set."""

    __slots__ = ("is_via_ref", "pointer", "seen", "trail", "view")

    def __init__(
        self, view: _View, pointer: str, seen: dict[str, str], trail: frozenset[str], is_via_ref: bool
    ) -> None:
        self.view, self.pointer, self.seen, self.trail, self.is_via_ref = view, pointer, seen, trail, is_via_ref


class _Dict(_Node, Mapping[str, object]):
    """An object of the view: its own members, and when it is a reference the target's members behind them, the
    siblings of the `$ref` taking the place of the target's members of the same name."""

    __slots__ = ("is_marker", "is_name_map", "own", "site", "target")

    def __init__(
        self,
        view: _View,
        own: dict[str, JsonValue],
        pointer: str,
        seen: dict[str, str],
        trail: frozenset[str],
        is_via_ref: bool,
        *,
        is_name_map: bool = False,
        is_marker: bool = False,
        target: "_Dict | None" = None,
    ) -> None:
        super().__init__(view, pointer if target is None else target.pointer, seen, trail, is_via_ref)
        self.own, self.is_name_map, self.is_marker, self.target = own, is_name_map, is_marker, target
        self.site = pointer

    def __getitem__(self, key: str) -> object:
        self.view.count()
        if key in self.own:
            item = self.own[key]
            if key.startswith("x-") and not self.is_name_map:
                return item
            return self.view.wrap(
                item,
                self.pointer_of(key),
                self.seen,
                self.trail,
                is_via_ref=self.is_via_ref,
                is_name_map=key in self.view.name_maps and not self.is_name_map,
            )
        if self.target is None:
            raise KeyError(key)
        return self.target[key]

    def __contains__(self, key: object) -> bool:
        """The resolver tests a name before it reads it. A miss counts as the read that raised KeyError did, and a hit
        not at all, because the read that follows counts it."""
        found = key in self.own or (self.target is not None and key in self.target)
        if not found:
            self.view.count()
        return found

    def __iter__(self) -> Iterator[str]:
        return iter(self.own if self.target is None else dict.fromkeys([*self.target, *self.own]))

    def __len__(self) -> int:
        return len(self.own) if self.target is None else len(dict.fromkeys([*self.target, *self.own]))

    def pointer_of(self, key: str) -> str:
        """The place in the document of the member, which for a target's member is the target's own."""
        if self.is_marker:
            return self.site
        if key not in self.own and self.target is not None:
            return self.target.pointer_of(key)
        return f"{self.site}/{escape(key)}"


class _List(_Node, Sequence[object]):
    __slots__ = ("items",)

    def __init__(
        self,
        view: _View,
        items: list[JsonValue],
        pointer: str,
        seen: dict[str, str],
        trail: frozenset[str],
        is_via_ref: bool,
    ) -> None:
        super().__init__(view, pointer, seen, trail, is_via_ref)
        self.items = items

    def __getitem__(self, index: int | slice) -> object:  # a slice gives a list, as the library asks
        if isinstance(index, slice):
            return [self[position] for position in range(*index.indices(len(self.items)))]
        self.view.count()
        return self.view.wrap(
            self.items[index],
            self.pointer_of(index),
            self.seen,
            self.trail,
            is_via_ref=self.is_via_ref,
        )

    def __len__(self) -> int:
        return len(self.items)

    def pointer_of(self, index: int | str) -> str:
        return f"{self.pointer}/{index}"


def _find_pointer(match: JSONPathNode) -> str:
    """The match's place in the document: the pointer of the nearest node of the view above it, then the keys below."""
    below: list[str | int] = []
    node = match
    while not isinstance(node.value, _Node) and (parent := node.parent()) is not None:
        below.append(node.location[-1])
        node = parent
    if not isinstance(node.value, _Node):
        return ""
    if not below:
        return node.value.pointer
    first = below.pop()
    pointer = node.value.pointer_of(first if isinstance(node.value, _Dict) else int(first))
    # a reference that ends at a scalar shows only the scalar
    if not below and not isinstance(match.value, dict | list):
        member = resolve(node.value.view.document, pointer)
        chain = follow_references(node.value.view.document, member) if isinstance(member, dict) else None
        if chain is not None and chain[0] is not None:
            return chain[0]
    return pointer + "".join(f"/{escape(str(part))}" for part in reversed(below))


def _list_members(node: JsonValue) -> Iterator[tuple[str | int, JsonValue]]:
    if isinstance(node, list):
        return enumerate(node)
    return iter(node.items() if isinstance(node, dict) else ())


def _find_named(document: JsonValue, name: str, name_maps: frozenset[str]) -> list[str]:
    """The pointers of the members called `name` at any depth of the document, each once, in the document order of the
    pointers. As in the view, a reference that navigates is not a member and a member whose value is one is given by the
    pointer where its chain ends, and an x- value is opaque (a reference in it is plain data) and a name map's keys are
    names. The document is walked once: the walk over the view takes 36 seconds on Stripe, because every unit expands
    the components it reaches again. Not recursive, so no depth or node count refuses it."""
    order = {"": 0}  # the document order of every member: a scalar target of a reference is given by its own pointer
    given: list[str] = []
    stack = [("", document, _list_members(document), False, False)]
    while stack:
        pointer, node, members, is_name_map, is_opaque = stack[-1]
        for key, value in members:
            is_container = isinstance(value, dict | list)
            place = f"{pointer}/{escape(str(key))}"
            is_value_opaque = is_opaque or (isinstance(key, str) and key.startswith("x-") and not is_name_map)
            is_value_map = isinstance(value, dict) and not is_value_opaque and key in name_maps and not is_name_map
            order.setdefault(place, len(order))
            if key == name and not (
                key == "$ref"
                and isinstance(node, dict)
                and not (is_name_map or is_opaque)
                and read_reference(document, node) is not None
            ):
                chain = (
                    follow_references(document, value)
                    if isinstance(value, dict) and not is_value_opaque and not is_value_map
                    else None
                )
                given.append(place if chain is None or chain[0] is None else chain[0])
            if is_container:
                stack.append((place, value, _list_members(value), is_value_map, is_value_opaque))
                break
        else:
            stack.pop()
    return sorted(dict.fromkeys(given), key=order.__getitem__)


def find_pointers(
    document: JsonValue,
    path: str,
    *,
    name_maps: frozenset[str] = frozenset(),
    units: frozenset[str] = frozenset(),
) -> list[str]:
    """The pointers into the document of what the JSONPath selects in its reference-transparent view, in the order
    found and without repeats. A reference whose target is on the way down, or was followed already in the unit this
    evaluation is in, ends the walk there. A path of the form `$..name` is the exception: it has no revisit rule and no
    node limit, and answers in the document order of the pointers. Raises SearchRefused for a path that does not parse,
    an evaluation over the node limit and a descent too deep for the path library to follow (never for that form)."""
    try:
        compiled = ENVIRONMENT.compile(path)
    except JSONPathError as error:
        token = getattr(error, "token", None)
        position = len(path) if token is None else token[1]
        raise SearchRefused(f"jsonpath: {path!r} does not parse at position {position}: {error.args[0]}") from error
    match compiled.segments:
        case ((_ast.DESCENDANT_SEGMENT, _, ((_ast.NAME_SELECTOR, _, name),)),):
            return _find_named(document, name, name_maps)
    view = _View(document, name_maps, units)
    root = view.wrap(document, "", {}, frozenset(), is_via_ref=False)
    try:
        return list(dict.fromkeys(_find_pointer(match) for match in compiled.finditer(root)))
    except _OverLimit:
        raise SearchRefused(f"jsonpath: {path!r} passes the limit of {NODE_CAP:,} nodes; narrow it") from None
    except (RecursionError, JSONPathRecursionError) as error:  # the library's own limit on a descent is the second
        raise SearchRefused(f"jsonpath: {path!r} descends deeper than the path library can follow") from error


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
    inheriting: dict[str, set[str]] = {}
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
                inheriting.setdefault(source + "/".join(value.path.split("/")[:3]), set()).add(pointer)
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
            hits.sort(key=lambda hit: (-hit[2], hit[1][0].id))
        elif order == "name":
            hits.sort(key=lambda hit: (self.source.units[hit[0]].display_name, hit[1][0].id))
        else:
            hits.sort(key=lambda hit: hit[1][0].id)
        return [
            self._write_hit(unit, matches, score if arguments.keyword is not None else None)
            for unit, matches, score in hits[: arguments.limit]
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
        return [unit for unit, _, _ in self.select(arguments) if unit in self.source.units]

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

    def select(self, arguments: Selection) -> list[tuple[str, list[Match], float]]:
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
                (unit, [Match(rows[unit][0], unit, unit)], 0.0)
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

    def _collect(self, found: list[list[Match]], exact: int) -> list[tuple[str, list[Match], float]]:
        """The units that every argument has a match in, each with its matches in document order and its best keyword
        score. A match on the root of a unit that holds primary units counts in each of them, the document's root
        excepted; the links, which are the arguments from `exact` on, name their units and are not counted so."""
        by_unit: dict[str, dict[int, dict[str, Match]]] = {}
        for argument, matches in enumerate(found):
            for match in matches:
                units = self.holds.get(match.pointer) if match.pointer and argument < exact else None
                for unit in units or [match.unit]:
                    by_unit.setdefault(unit, {}).setdefault(argument, {}).setdefault(match.pointer, match)
        return [
            (
                unit,
                sorted({m.pointer: m for matches in arguments.values() for m in matches.values()}.values()),
                max((m.score for m in arguments.get(0, {}).values()), default=0.0),
            )
            for unit, arguments in by_unit.items()
            if len(arguments) == len(found)
        ]

    def _write_hit(self, unit: str, matches: list[Match], score: float | None) -> SearchHit:
        targets = [match.pointer if is_within(match.pointer, unit) else unit for match in matches]
        pruner = _Pruner(self.source.document, unit, self.source.write_header(unit), self.source.name)
        tree, is_pruned = pruner.prune(list(dict.fromkeys(targets)))
        text = f"{pruner.header}\n{write(tree)}" if pruner.header else write(tree)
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


class _Pruner:
    """The pruned tree of one unit: the route to every match first, the matched strings cut as far as that needs, then
    the contents of matched objects and arrays breadth first, all under the cap in unquoted notation with the header."""

    def __init__(self, document: JsonValue, root: str, header: str, name: str = "") -> None:
        self.base = resolve(document, root)
        self.root = root
        self.header = header
        self.name = name

    def prune(self, targets: Sequence[str]) -> tuple[JsonValue, bool]:
        """The tree and whether the cap cost it a route, a cut string or contents."""
        routes = [self._read_route(target) for target in targets]
        values = [self._read_value(route) for route in routes]
        strings = {route: value for route, value in zip(routes, values, strict=True) if isinstance(value, str)}
        cutters = {route: _prepare_cut(text) for route, text in strings.items()}
        lengths = {route: length for route, (length, _) in cutters.items()}

        def attempt(paths: Sequence[tuple[str | int, ...]], level: int | None) -> JsonValue | None:
            cuts = {
                path: cutters[path][1](level)
                for path in paths
                if level is not None and path in strings and lengths[path] > level
            }
            tree = self._build(paths, cuts)
            return tree if self._fits(tree) else None

        if (tree := attempt(routes, None)) is not None:
            return self._add_contents(tree, routes, values)
        longest = max(lengths.values(), default=0)
        level = self._find_level(routes, attempt, longest)
        if level is not None:
            return attempt(routes, level), True
        kept = self._find_prefix(routes, attempt)
        level = self._find_level(routes[:kept], attempt, longest)
        tree = attempt(routes[:kept], level or 0)
        if tree is None:  # not even the unit's shell fits beside the header, which is then cut as a long string is
            tree = self._build([], {})
            cut = Renderer.cut(self.header, lambda text: count_tokens(f"{text}\n{write(tree)}") <= CAP, is_forced=True)
            assert cut is not None, "a cut header and the unit's shell fit the cap"
            self.header = cut
        return tree, True

    @staticmethod
    def _find_level(
        paths: Sequence[tuple[str | int, ...]],
        attempt: Callable[[Sequence[tuple[str | int, ...]], int | None], JsonValue | None],
        longest: int,
    ) -> int | None:
        """The most tokens a matched string keeps so that the routes fit, None when not even the marker alone does."""
        if attempt(paths, 0) is None:
            return None
        low, high = 0, longest
        while high - low > 1:
            middle = (low + high) // 2
            if attempt(paths, middle) is None:
                high = middle
            else:
                low = middle
        return low

    @staticmethod
    def _find_prefix(
        routes: Sequence[tuple[str | int, ...]],
        attempt: Callable[[Sequence[tuple[str | int, ...]], int | None], JsonValue | None],
    ) -> int:
        """The most routes, from the first, that fit with every matched string cut to its marker."""
        low, high = 0, len(routes)
        while high - low > 1:
            middle = (low + high) // 2
            if attempt(routes[:middle], 0) is None:
                high = middle
            else:
                low = middle
        return low

    def _add_contents(
        self, routes_tree: JsonValue, routes: Sequence[tuple[str | int, ...]], values: Sequence[JsonValue]
    ) -> tuple[JsonValue, bool]:
        containers = [route for route, value in zip(routes, values, strict=True) if isinstance(value, dict | list)]
        source = walk_breadth_first([self._read_value(route) for route in containers])
        next(source)  # the list of matched containers itself
        places: list[tuple[str | int, ...]] = [()]
        nodes: list[tuple[str | int, ...]] = []

        def have(count: int) -> bool:
            while len(nodes) < count and (following := next(source, None)):
                parent, slot, _ = following
                path = containers[int(slot)] if parent == 0 else (*places[parent], slot)
                places.append(path)
                if parent != 0:
                    nodes.append(path)
            return len(nodes) >= count

        def fits(count: int) -> bool:
            return self._fits(self._build([*routes, *nodes[:count]], {}))

        fitting, failing, step = 0, None, 1
        while failing is None:
            if not have(step):
                if fits(len(nodes)):
                    fitting = len(nodes)
                else:
                    failing = len(nodes)
                break
            if fits(step):
                fitting, step = step, step * 2
            else:
                failing = step
        while failing is not None and failing - fitting > 1:
            middle = (fitting + failing) // 2
            if fits(middle):
                fitting = middle
            else:
                failing = middle
        return self._build([*routes, *nodes[:fitting]], {}), have(fitting + 1)

    def _fits(self, tree: JsonValue) -> bool:
        return count_tokens(f"{self.header}\n{write(tree)}") <= CAP

    def _read_route(self, pointer: str) -> tuple[str | int, ...]:
        """The keys and indexes from the unit's root to the node."""
        node, route = self.base, []
        for token in pointer[len(self.root) :].split("/")[1:]:
            step: str | int = int(token) if isinstance(node, list) else unescape(token)
            node = node[step]
            route.append(step)
        return tuple(route)

    def _read_value(self, route: tuple[str | int, ...]) -> JsonValue:
        node = self.base
        for step in route:
            node = node[step]
        return node

    def _build(self, paths: Sequence[tuple[str | int, ...]], cuts: Mapping[tuple[str | int, ...], str]) -> JsonValue:
        """The unit's node with only the members on the paths and the `$ref` of every reference on the way, in document
        order, and a count of what was left out."""
        slots: dict[tuple[str | int, ...], set[str | int]] = {}
        for path in paths:
            for depth in range(len(path)):
                slots.setdefault(path[:depth], set()).add(path[depth])

        def shape(node: JsonValue, path: tuple[str | int, ...]) -> JsonValue:
            if isinstance(node, dict):
                kept = slots.get(path, set()) | ({"$ref"} if isinstance(node.get("$ref"), str) else set())
                members = {key: shape(item, (*path, key)) for key, item in node.items() if key in kept}
                return {**members, "$elided": len(node) - len(members)} if len(members) < len(node) else members
            if isinstance(node, list):
                kept = slots.get(path, set())
                items = [shape(item, (*path, index)) for index, item in enumerate(node) if index in kept]
                return [*items, {"$elided": len(node) - len(items)}] if len(items) < len(node) else items
            return cuts.get(path, node)

        return name_references(self.name, shape(self.base, ()))


def _prepare_cut(text: str) -> tuple[int, Callable[[int], str]]:
    """The string's tokens, and the function that gives its first `keep` tokens and a marker with the number cut."""
    encoding = load_encoding()
    tokens = encoding.encode_ordinary(text)
    starts = encoding.decode_with_offsets(tokens)[1]
    return len(tokens), lambda keep: f"{text[: starts[keep]]}... [{len(tokens) - keep} tokens cut]"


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
