"""The tool specs a surface wraps, and the answers to their calls.

The measured set is P3's four tools (p3_agent.tools), ported: the names and filter arguments come from the mapping, the
ranking is the retriever's own dense and bm25-ident ranking, and the text is the retriever's render. The schema set is
direct search at a fixed size: its argument schema is the search arguments' JSON Schema with an enum only where the
document holds at most 20 values, and its calls go to the retriever's methods of the same names. The product never
imports an experiment.
"""

from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Any, Literal, NamedTuple, Protocol

from pydantic import BaseModel, Field, JsonValue, RootModel, ValidationError, create_model

from jsonrag.aggregate import TOP_GROUPS, Aggregation, Statistics
from jsonrag.contracts import Frozen
from jsonrag.document_set import DocumentSet
from jsonrag.leaf_table import TOP_VALUES, ListedValues, SearchOptions
from jsonrag.mapping import Mapping as AdapterMapping
from jsonrag.matching import Index, order_best_first
from jsonrag.render import Result
from jsonrag.search import SearchHit
from jsonrag.search_arguments import AGGREGATE_SCHEMA, SEARCH_SCHEMA
from jsonrag.tokens import count_tokens

LINES = 10  # results of find and search_text, P3's
OPTIONS_CAP = 4_000  # o200k_base tokens in the search_options tool's answer
HITS_CAP = 8_000  # o200k_base tokens in the search tool's answer, the size of the default list
MATCHES_SHOWN = 20  # pointers a search answer lists on its matches line and on its reached by line, each
REFERENCE = "$ref"
FIND_UNIT = "find_unit"  # the measured tools of a mapping with several primary unit types, which take the type
GET_UNIT = "get_unit"
PRESET_SCHEMA_TOOLS = frozenset({"search", "aggregate", "list_values"})  # the schema tools the preset adds to the four
Schema = dict[str, JsonValue]


@dataclass(frozen=True)
class ToolSpec:
    """One tool, framework-neutral: `parameters` is a JSON Schema object."""

    name: str
    description: str
    parameters: Schema


@dataclass(frozen=True)
class ToolSpecs:
    """What a surface wraps: the default agent preset, the reply reader it assumes, and the tools offered. `measured`
    holds the four measured tools, none when the caller left them out. `schema` holds the three schema tools of the
    preset (search, aggregate and list_values) when `measured` is on and `schema` is off, so the preset's seven tools are
    the two together; the whole schema set is there when `schema` is on, and nothing when both are off."""

    preset: Literal["hybrid"]
    reply_reader: Literal["repair parser"]
    measured: tuple[ToolSpec, ...]
    schema: tuple[ToolSpec, ...]


class ToolAnswer(NamedTuple):
    """The text that goes back to the model for one call, and whether it is an error."""

    text: str
    is_error: bool


class ToolError(Exception):
    """A measured tool call the retriever cannot answer: an unknown id, or a pointer no reference names."""


class SchemaTools(Protocol):
    """The retriever's own methods the schema set calls."""

    def search_arguments(self, arguments: Mapping[str, JsonValue]) -> list[SearchHit]: ...
    def aggregate_arguments(self, arguments: Mapping[str, JsonValue]) -> Aggregation: ...
    def get(self, pointer: str) -> Result: ...
    def expand(self, pointer: str, depth: int | None = None) -> Result: ...
    def list_values(self, key: str, prefix: str | None = None) -> ListedValues: ...
    def search_options(self) -> SearchOptions: ...


class _Query(Frozen):
    """What find and search_text read; each tool's own model words the field and adds its filters."""

    query: str


class _Id(Frozen):
    """What a get of a unit reads; the tool's own model words the field and adds the type."""

    id: str


class _Pointer(Frozen):
    """What expand_ref reads; the tool's own model words the field."""

    pointer: str


class _Get(Frozen):
    pointer: str = Field(description="An RFC 6901 pointer, or a reference as written, such as one from a hit.")


class _Expand(Frozen):
    pointer: str = Field(description="An RFC 6901 pointer, or a reference as written.")
    depth: int | None = Field(default=None, description="The references to follow at most, from 0.")


class _ListValues(Frozen):
    key: str = Field(description="A key of search options, a place of one written <owner>.<key>, or a long name.")
    prefix: str | None = Field(default=None, description="Only the values that start with it.")


class _NoArguments(Frozen):
    pass


class _Object(RootModel[dict[str, JsonValue]]):
    """The arguments of search or aggregate, whose own JSON Schema checks them."""


class _Tool[Arguments: BaseModel](NamedTuple):
    spec: ToolSpec
    is_measured: bool
    model: type[Arguments]
    run: Callable[[Arguments], str]


def _plain(node: JsonValue, defs: Mapping[str, JsonValue]) -> JsonValue:
    """A JSON Schema as a tool-calling API takes it: references inlined, no titles or defaults, an optional argument
    written by leaving it out (`anyOf` with null becomes its other branch)."""
    if isinstance(node, list):
        return [_plain(item, defs) for item in node]
    if not isinstance(node, dict):
        return node
    if REFERENCE in node:
        target = defs[str(node[REFERENCE]).rpartition("/")[2]]
        assert isinstance(target, dict)
        return _plain({**target, **{key: value for key, value in node.items() if key != REFERENCE}}, defs)
    out = {
        key: {name: _plain(value, defs) for name, value in node[key].items()}  # a property is a name, never a keyword
        if key == "properties" and isinstance(node[key], dict)
        else _plain(node[key], defs)
        for key in node
        if key not in ("title", "default", "$defs")
    }
    options = out.get("anyOf")
    if isinstance(options, list) and {"type": "null"} in options:
        kept = [option for option in options if option != {"type": "null"}]
        del out["anyOf"]
        if len(kept) == 1 and isinstance(kept[0], dict):
            return {**kept[0], **out}
        out["anyOf"] = kept
    return out


def _dict(value: JsonValue) -> Schema:
    assert isinstance(value, dict)
    return value


def _write_schema(raw: Mapping[str, JsonValue]) -> Schema:
    return _dict(_plain(dict(raw), _dict(raw.get("$defs", {}))))


def _write_measured_schema(model: type[BaseModel]) -> Schema:
    """As P3 described its tools: the model's JSON Schema without its titles."""
    schema = model.model_json_schema()
    schema.pop("title")
    for field in _dict(schema["properties"]).values():
        _dict(field).pop("title")
    return schema


def _write_search_schema(options: SearchOptions) -> Schema:
    """The search arguments' schema. A declared key whose values the document holds at most 20 of gets its own filter
    variant with those values as an enum. The datatype argument meets either vocabulary, so it lists the datatypes of
    each vocabulary that holds at most 20, once each, and when another vocabulary is left out pairs that enum with a
    plain string. Every other key stays a plain string. The call is still checked against the schema without enums, so
    a value that does not occur gets search's error that lists the closest."""
    schema = _write_schema(SEARCH_SCHEMA)
    filters = _dict(_dict(schema["properties"])["filters"])
    generic = _dict(filters["items"])
    fields = _dict(generic["properties"])
    variants: list[JsonValue] = []
    for key, counts in options.declared.items():
        if 0 < len(counts) <= TOP_VALUES:
            values: list[JsonValue] = list(counts)
            own = {
                **fields,
                "key": {"type": "string", "enum": [key]},
                "equals": {"enum": values},
                "in": {"type": "array", "items": {"enum": values}, "minItems": 1},
            }
            variants.append({**generic, "properties": own, "required": ["key"]})
    inlined = [found for found in options.datatypes.values() if len(found) <= TOP_VALUES]
    names: list[JsonValue] = list(dict.fromkeys(name for found in inlined for name in found))
    if names:
        datatype = _dict(fields["datatype"])
        fields["datatype"] = (
            {**datatype, "enum": names}
            if len(inlined) == len(options.datatypes)
            else {
                "description": datatype["description"],
                "anyOf": [{"type": "string", "enum": names}, {"type": "string"}],
            }
        )
    if variants:
        filters["items"] = {"anyOf": [*variants, generic]}
    return schema


def _write_pointers(pointers: Sequence[str], shown: int) -> str:
    if len(pointers) <= shown:
        return ", ".join(pointers)
    left = len(pointers) - shown
    return f"{', '.join(pointers[:shown])} and {left} more" if shown else f"{left} pointers"


def _write_hit(hit: SearchHit, shown: int) -> str:
    lines = [hit.text, f"matches: {_write_pointers(hit.matches, shown)}"]
    if hit.reached_by:
        lines.append(f"reached by: {_write_pointers(hit.reached_by, shown)}")
    if hit.is_pruned:
        lines.append("pruned to the cap; get and expand open what it left out")
    return "\n".join(lines)


def _join_hits(blocks: Sequence[str], left: int) -> str:
    note = [f"{left} {'hit' if left == 1 else 'hits'} left out; lower the limit or narrow the search."] if left else []
    return "\n\n".join([*blocks, *note])


def _write_hits(hits: Sequence[SearchHit]) -> str:
    """The hits whole, in order, while the answer with its closing line stays within HITS_CAP tokens. The first hit is
    always written, with fewer pointers on its lines when its tree and they together do not fit."""
    if not hits:
        return "Nothing found."
    blocks: list[str] = []
    for position, hit in enumerate(hits):
        candidate = [*blocks, _write_hit(hit, MATCHES_SHOWN)]
        if count_tokens(_join_hits(candidate, len(hits) - position - 1)) > HITS_CAP:
            break
        blocks = candidate
    if not blocks:
        fits = (
            shown
            for shown in range(MATCHES_SHOWN - 1, -1, -1)
            if count_tokens(_join_hits([_write_hit(hits[0], shown)], len(hits) - 1)) <= HITS_CAP
        )
        blocks = [_write_hit(hits[0], next(fits, 0))]
    return _join_hits(blocks, len(hits) - len(blocks))


def _write_values(listed: ListedValues) -> str:
    lines = [f"{value}: {count}" for value, count in listed.values]
    return "\n".join([*lines, f"distinct values: {listed.distinct}; occurrences of the rest: {listed.rest}"])


def _write_statistics(lead: str, statistics: Statistics) -> list[str]:
    sums = "no numbers" if statistics.sum is None else f"sum {statistics.sum}, mean {statistics.mean}"
    lines = [f"{lead}values: {statistics.values}; not numbers: {statistics.not_numbers}; {sums}"]
    return lines + [f"{lead}p{p.percentile}: {p.value} at {p.pointer}" for p in statistics.percentiles]


def _write_aggregation(found: Aggregation) -> str:
    lines = [f"units: {found.units}"]
    if found.statistics is not None:
        lines += _write_statistics("", found.statistics)
    for group in found.groups:
        lines.append(f"group {group.key}: {group.units} units")
        if group.statistics is not None:
            lines += _write_statistics("  ", group.statistics)
    if found.groups or found.group_count:
        lines.append(
            f"groups: {found.group_count}; units in the groups left out: {found.units_left_out}; "
            f"units with no group value: {found.units_without_group}"
        )
    return "\n".join(lines)


def _write_options(options: SearchOptions) -> str:
    """The sorts, the datatypes and the declared keys, then the keys that have several places and the other keys by how
    often they occur, as many values, places lines and keys as fit OPTIONS_CAP tokens in that order, with the count of
    the ones left out. What is always written, a line for each vocabulary and declared key with its count of values
    left out, is the mapping's size, not the document's, so the cap holds for any document: the places lines depend on
    the document and are cut like the keys."""
    first = [(f"datatypes ({name})", list(found), len(found), "") for name, found in options.datatypes.items() if found]
    first += [
        (
            f"filter key {key}",
            [f"{value} ({count})" for value, count in list(counts.items())[:TOP_VALUES]],
            len(counts),
            ", list_values gives them",
        )
        for key, counts in options.declared.items()
    ]
    places = [
        f"places of {key}: {', '.join(f'{place} ({count})' for place, count in found.items())}"
        for key, found in options.places.items()
    ]
    longs = [
        f"long names of {key}: {', '.join(f'{name} ({count})' for name, count in found.counts.items())}"
        f"{f'; {found.rest} more long names' if found.rest else ''}"
        for key, found in options.long_names.items()
    ]
    keys = [f"{key}: {count}" for key, count in options.keys.items()]
    total = sum(len(items) for _, items, _, _ in first) + len(places) + len(longs) + len(keys)

    def write(shown: int) -> str:
        left = shown
        lines = [f"sorts: {', '.join(options.sorts)}"]
        for lead, items, count, hint in first:
            taken = min(left, len(items))
            left -= taken
            more = f"{count - taken} more values{hint}" if count > taken else ""
            lines.append(f"{lead}: {', '.join(items[:taken])}{'; ' if taken and more else ''}{more}")
        lines += places[:left]
        if len(places) > left:
            lines.append(
                f"{len(places) - left} more keys with several places; list_values gives the values of a place."
            )
        left = max(0, left - len(places))
        lines += longs[:left]
        if len(longs) > left:
            lines.append(f"{len(longs) - left} more places with several long names; a long name is a place's argument.")
        left = max(0, left - len(longs))
        lines.append("other keys, most frequent first, with their number of distinct values:")
        lines += keys[:left]
        if len(keys) > left:
            lines.append(
                f"{len(keys) - left} more keys; a keyword over keys finds one, and an unknown key's error lists the five closest."
            )
        return "\n".join(lines)

    low, high = 0, min(total, OPTIONS_CAP)  # an item is at least a token
    while low < high:
        middle = (low + high + 1) // 2
        if count_tokens(write(middle)) <= OPTIONS_CAP:
            low = middle
        else:
            high = middle - 1
    while low and count_tokens(write(low)) > OPTIONS_CAP:  # a longer text is not always more tokens
        low -= 1
    return write(low)


class Toolbox:
    """The specs and the calls of one retriever. The measured tools rank with `index` over the primary units of
    `documents` and the rest-of-document units `rest_ids` names, and filter the primary units by the values it declares,
    as (argument name, value, unit id) rows."""

    def __init__(
        self,
        mapping: AdapterMapping,
        documents: DocumentSet,
        index: Index,
        answers: SchemaTools,
        rest_ids: Sequence[str],
    ) -> None:
        self._mapping = mapping
        self._documents = documents
        self._index = index
        self._primary = documents.primary
        self._rest = frozenset(rest_ids)
        self._ranked = [*self._primary, *rest_ids]  # the index's segments: the primary units, then the rest units
        self._answers = answers
        self._admitted: dict[str, dict[str, set[str]]] = {name: {} for name in mapping.tools.filters}
        for name, value, pointer in documents.declared:
            self._admitted[name].setdefault(value.casefold(), set()).add(pointer)
        self._types = [documents.units[pointer].type for pointer in self._primary]
        self._type_of = dict(zip(self._primary, self._types, strict=True))
        self._is_several = len(mapping.primary_unit_types) > 1
        self._unit = "unit" if self._is_several else mapping.primary_unit_type
        self._find_name, self._get_name = (
            (FIND_UNIT, GET_UNIT) if self._is_several else (mapping.tools.find, mapping.tools.get)
        )

    def _read_type(self, arguments: BaseModel) -> frozenset[str] | None:
        """The type a call names, None when it names none. A type that is not a primary unit type is the call's error.
        The field exists only on a set of several primary types, so it is read by name."""
        asked = getattr(arguments, "type", None) if self._is_several else None
        if asked is None:
            return None
        try:
            return self._mapping.require_primary([str(asked)])
        except ValueError as refused:
            raise ToolError(str(refused)) from refused

    @cached_property
    def _tools(self) -> dict[str, _Tool[Any]]:
        return {tool.spec.name: tool for tool in [*self._make_measured(), *self._make_schema()]}

    def _make_measured(self) -> list[_Tool[Any]]:
        """The four measured tools."""
        unit = self._unit
        plural = f"{unit}s"
        names = self._mapping.tools
        listing = ", ".join(self._mapping.primary_unit_types)
        type_argument = (
            {"type": (str | None, Field(default=None, description=f"Only this type of unit: one of {listing}."))}
            if self._is_several
            else {}
        )
        find = create_model(
            "Find",
            __base__=_Query,
            query=(str, Field(description=f"What the {unit} does, in words.")),
            **type_argument,
            **{name: (str | None, Field(default=None, description=f.description)) for name, f in names.filters.items()},
        )
        get = create_model(
            "Get",
            __base__=_Id,
            id=(str, Field(description=f"{_article(unit).capitalize()} {unit} id from a list of {plural}.")),
            **type_argument,
        )
        expand = create_model(
            "Expand",
            __base__=_Pointer,
            pointer=(str, Field(description="A JSON pointer to a component, as written in a reference.")),
        )
        search = create_model("Search", __base__=_Query, query=(str, Field(description="Words to search for.")))
        entries = [
            (
                self._find_name,
                (
                    f"Find the {plural} that match a description, best first, each line ending in its id. Use it to "
                    f"locate {plural} by meaning when the Context does not hold the one you need."
                ),
                find,
                self._find,
            ),
            (
                self._get_name,
                (
                    f"Read one {unit} in full by its id, the pointer that ends a header or a stub. Use it when the "
                    f"Context shows only a stub or part of the {unit}."
                ),
                get,
                self._get,
            ),
            (
                "expand_ref",
                (
                    f"Read one component that {_article(unit)} {unit} refers to. Use it when a render shows a $ref or "
                    "an $omitted marker and you need its target."
                ),
                expand,
                self._expand_ref,
            ),
            (
                "search_text",
                (
                    f"Find the {plural} whose text contains the given words, best first. Use it for an exact word, "
                    "name or identifier that find may miss."
                ),
                search,
                self._search_text,
            ),
        ]
        return [
            _Tool(ToolSpec(name, description, _write_measured_schema(model)), True, model, run)
            for name, description, model, run in entries
        ]

    def _make_schema(self) -> list[_Tool[Any]]:
        """The six schema tools."""
        options = self._answers.search_options()
        return [
            _Tool(
                ToolSpec(
                    "search",
                    (
                        "Search the keys and values of the whole document. A hit is a part of it with what matched, as a pruned tree. "
                        "Use it to find the parts that hold a given key, value, range or link, wherever they are. "
                        "Give a keyword, a jsonpath, a filter or a link; every argument given must match in a hit. A filter tests a "
                        "key's value (equals, in, range with min and max, prefix, exists) or a datatype. search_options and "
                        "list_values say which keys and datatypes exist."
                    ),
                    _write_search_schema(options),
                ),
                False,
                _Object,
                self._search,
            ),
            _Tool(
                ToolSpec(
                    "aggregate",
                    (
                        "Count over the whole document: a Context holds only part of it, and this counts all of it. Use it for "
                        "how many, how much, the highest or lowest, and the share of each group. It counts the units a search of "
                        "the same arguments would return, with no limit; with no keyword, "
                        "jsonpath, filter or link, every primary unit. Give a value (a key, a place of search_options or a long name) for the "
                        "number of values, their sum and mean and the percentiles asked (0 to 100, nearest rank, over "
                        "numbers, strings or datetimes, which order as instants, each a value of the document with its pointer), and a "
                        f"group (a key, a place or a long name) for that over each of the {TOP_GROUPS} groups with the most units. A unit with two "
                        "group values counts in both groups; a unit is left out only when none of its groups is listed. A group that is a "
                        "datetime place can be grouped by day, month or year with group_by."
                    ),
                    _write_schema(AGGREGATE_SCHEMA),
                ),
                False,
                _Object,
                self._aggregate,
            ),
            _Tool(
                ToolSpec(
                    "get",
                    "Read the node at a pointer: its default render, at most 4,000 tokens.",
                    _write_schema(_Get.model_json_schema()),
                ),
                False,
                _Get,
                self._get_node,
            ),
            _Tool(
                ToolSpec(
                    "expand",
                    (
                        "Expand the references of a node, 4,000 tokens at a time. A reference beyond that is left as an "
                        "$omitted stub; expanding its target continues."
                    ),
                    _write_schema(_Expand.model_json_schema()),
                ),
                False,
                _Expand,
                self._expand,
            ),
            _Tool(
                ToolSpec(
                    "list_values",
                    (
                        f"List a key's {TOP_VALUES} most frequent values with their counts, how many distinct values it has "
                        "and how many occurrences the rest account for. Use it to see which values a key takes over the whole "
                        "document, for a list of all of them or before a filter or a count."
                    ),
                    _write_schema(_ListValues.model_json_schema()),
                ),
                False,
                _ListValues,
                self._list_values,
            ),
            _Tool(
                ToolSpec(
                    "search_options",
                    (
                        "List the filter keys with their values, the other keys by how often they occur, the places of a key "
                        "that has several, the long names of a place that has several, the datatypes (datetime among them) "
                        "and the sorts. A long list is cut; a keyword over keys finds a key "
                        "left out."
                    ),
                    _write_schema(_NoArguments.model_json_schema()),
                ),
                False,
                _NoArguments,
                lambda _: _write_options(self._answers.search_options()),
            ),
        ]

    def specs(self, *, measured: bool, schema: bool) -> ToolSpecs:
        found = self._tools.values()
        return ToolSpecs(
            preset="hybrid",
            reply_reader="repair parser",
            measured=tuple(tool.spec for tool in found if measured and tool.is_measured),
            schema=tuple(tool.spec for tool in found if not tool.is_measured and _is_offered(tool, measured, schema)),
        )

    def call(self, name: str, arguments: str | Mapping[str, JsonValue], *, measured: bool, schema: bool) -> ToolAnswer:
        """The answer to one call. The measured tools word their errors as P3's do, behind `Error: `, and an
        unknown unit id's goes on to say what an id is; a schema tool's refusal is the retriever method's own message,
        unchanged."""
        tool = self._tools.get(name)
        if tool is None or not _is_offered(tool, measured, schema):
            return ToolAnswer(f"Error: there is no tool named {name}.", True)
        try:  # P3 validated the text itself, so a measured tool's errors are the model's, not a parser's before it
            checked = (
                tool.model.model_validate_json(arguments)
                if isinstance(arguments, str)
                else tool.model.model_validate(dict(arguments))
            )
        except ValidationError as invalid:
            return _refuse(name, _write_problems(invalid))
        try:
            return ToolAnswer(tool.run(checked), False)
        except ToolError as refused:
            return ToolAnswer(f"Error: {refused}", True)
        except ValueError as refused:  # a retriever method's refusal, SearchRefused included
            return ToolAnswer(str(refused), True)
        except (
            RecursionError,
            OverflowError,
        ) as unreadable:  # a value nested too deep
            return _refuse(name, str(unreadable))

    def _find(self, arguments: _Query) -> str:
        """Up to 10 units ranked by the dense ranking (by bm25-ident when the index embeds nothing, which lists no unit
        that shares no word with the query), among those that meet the filter arguments given. The filters are the
        mapping's, so they are read by name."""
        given = {name: getattr(arguments, name, None) for name in self._admitted}
        wanted = {name: str(value) for name, value in given.items() if value}
        types = self._read_type(arguments)
        candidates = {
            position
            for position, pointer in enumerate(self._primary)
            if (types is None or self._types[position] in types)
            and all(pointer in self._admitted[name].get(value.casefold(), ()) for name, value in wanted.items())
        }
        if types is None and not wanted:  # a rest-of-document unit has no type and no filter value
            candidates |= set(range(len(self._primary), len(self._ranked)))
        lexical = self._index.embedder is None
        scores = (self._index.score_lexical if lexical else self._index.score_dense)(arguments.query)
        order = order_best_first(scores) if candidates else []
        matching = [position for position in order if position in candidates]
        ranked = [position for position in matching if not lexical or scores[position] > 0][:LINES]
        return "\n".join(self._write_stub(position) for position in ranked) or f"No {self._unit}s found."

    def _search_text(self, arguments: _Query) -> str:
        """Up to 10 units ranked by bm25-ident over the same view texts, the rest-of-document units among them. It ranks
        every unit, one that matches nothing last at score 0, and a lexical search does not list those."""
        ranked = self._rank_text(arguments.query)
        return "\n".join(self._write_stub(position) for position in ranked) or f"No {self._unit}s found."

    def _rank_text(self, query: str) -> list[int]:
        scores = self._index.score_lexical(query)
        return [position for position in order_best_first(scores)[:LINES] if scores[position] > 0]

    def _write_nearest(self, text: str) -> str:
        """The ids the text search returns for the text, which a miss lists."""
        ids = [self._ranked[position] or "#" for position in self._rank_text(text)]
        return ", ".join(ids) or "none: no text holds a word of it"

    def _write_stub(self, position: int) -> str:
        return self._documents.stub(self._ranked[position]).text

    def _get(self, arguments: _Id) -> str:
        """The unit the id names, read loosely on pointers only: a pointer written without its document names the one
        document that has a node there, and a pointer to a node that is no unit names the unit that holds it, the
        rest-of-document unit when no primary unit does. A miss lists the ids the text search returns for the id as
        sent."""
        types = self._read_type(arguments)
        try:
            pointer = self._find_holder(self._read_id(arguments.id), {*self._type_of, *self._rest})
        except ToolError:
            pointer = None
        if pointer is None or types and self._type_of.get(pointer) not in types:
            raise ToolError(
                f"there is no {getattr(arguments, 'type', None) or self._unit} with id {arguments.id}; the ids nearest "
                f"to it, by a text search of it, are {self._write_nearest(arguments.id)}; "
                f"{self._find_name} and search_text list more"
            )
        return self._read_unit(pointer).text

    def _read_unit(self, pointer: str) -> Result:
        """The unit's render: the rest-of-document unit's as a ranked list holds it, for any other its default."""
        return self._documents.listed(pointer) if pointer in self._rest else self._documents.get(pointer)

    def _find_holder(self, pointer: str, among: Container[str]) -> str | None:
        """The id in `among` that is, or is the nearest ancestor of, the node at the id; None for an id that names no
        node and for a node that no id in `among` holds."""
        if not self._documents.is_resolved(pointer):
            return None
        part, local = self._documents.read_id(pointer)
        while (held := self._documents.compose(part, local)) not in among:
            if not local:
                return None
            local = local.rpartition("/")[0]
        return held

    def _read_id(self, given: str) -> str:
        try:
            return self._read_loosely(given)
        except ValueError as refused:
            raise ToolError(str(refused)) from refused

    def _read_loosely(self, given: str) -> str:
        """The id the text names, in its canonical form; a pointer with no document name in a set names the one
        document that has a node there. Raises ValueError for any other id the set cannot read."""
        try:
            return self._documents.read_pointer(given)
        except ValueError:
            if (bare := self._documents.resolve_bare(given)) is None:
                raise
            return bare

    def _expand_ref(self, arguments: _Pointer) -> str:
        """One component as the retriever expands it. Only what a reference points at is answered, found loosely as a
        unit is: a node inside a component names the component. Any other pointer would hand back the whole document or a
        unit's own render. A miss lists the ids the text search returns for the pointer as sent."""
        try:
            pointer = self._find_component(arguments.pointer)
        except ToolError as miss:
            raise ToolError(
                f"{miss}; the ids nearest to it, by a text search of it, are {self._write_nearest(arguments.pointer)}"
            ) from miss
        return self._documents.expand_component(pointer).text

    def _find_component(self, given: str) -> str:
        pointer = self._read_id(given)
        components = self._documents.components
        if pointer not in components and (pointer := self._find_holder(pointer, components)) is None:
            raise ToolError(f"the pointer {given} is not a component {_article(self._unit)} {self._unit} refers to")
        if not self._documents.is_resolved(pointer):
            raise ToolError(f"the pointer {given} does not resolve")
        return pointer

    def _get_node(self, arguments: _Get) -> str:
        """The node at the pointer, read loosely on a pointer with no document name: `#` is the rest-of-document unit
        where a document has one."""
        located = self._read_loosely(arguments.pointer)
        return self._read_unit(located).text if located in self._rest else self._answers.get(located).text

    def _expand(self, arguments: _Expand) -> str:
        return self._answers.expand(self._read_loosely(arguments.pointer), arguments.depth).text

    def _search(self, arguments: _Object) -> str:
        return _write_hits(self._answers.search_arguments(arguments.root))

    def _aggregate(self, arguments: _Object) -> str:
        return _write_aggregation(self._answers.aggregate_arguments(arguments.root))

    def _list_values(self, arguments: _ListValues) -> str:
        return _write_values(self._answers.list_values(arguments.key, arguments.prefix))


def _is_offered(tool: _Tool[Any], measured: bool, schema: bool) -> bool:
    """The measured tools go with `measured`, the schema tools with `schema`, and with `measured` alone the three the
    preset adds to the four."""
    return measured if tool.is_measured else schema or measured and tool.spec.name in PRESET_SCHEMA_TOOLS


def _refuse(name: str, problems: str) -> ToolAnswer:
    return ToolAnswer(f"Error: the arguments of {name} are not valid: {problems}", True)


def _write_problems(invalid: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in invalid.errors())


def _article(noun: str) -> str:
    return "an" if noun[:1].lower() in "aeiou" else "a"
