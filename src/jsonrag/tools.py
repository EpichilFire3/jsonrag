"""The tool specs a surface wraps, and the answers to their calls.

The measured set is P3's four tools (p3_agent.tools), ported: the names and filter arguments come from the mapping, the
ranking is the retriever's own dense and bm25-ident ranking, and the text is the retriever's render. The schema set is
direct search at a fixed size: its argument schema is the search arguments' JSON Schema with an enum only where the
document holds at most 20 values, and its calls go to the retriever's methods of the same names. The product never
imports an experiment.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Literal, NamedTuple, Protocol

from pydantic import BaseModel, Field, JsonValue, RootModel, ValidationError, create_model

from jsonrag import pointers
from jsonrag.aggregate import TOP_GROUPS, Aggregation, Statistics
from jsonrag.contracts import Frozen
from jsonrag.leaf_table import TOP_VALUES, ListedValues, SearchOptions
from jsonrag.mapping import Mapping as AdapterMapping
from jsonrag.matching import Index, order_best_first
from jsonrag.render import Renderer, Result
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
Schema = dict[str, JsonValue]


@dataclass(frozen=True)
class ToolSpec:
    """One tool, framework-neutral: `parameters` is a JSON Schema object."""

    name: str
    description: str
    parameters: Schema


@dataclass(frozen=True)
class ToolSpecs:
    """What a surface wraps: the default agent preset, the reply reader it assumes, and the two sets, each empty when
    the caller left it out."""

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


class _Get(Frozen):
    pointer: str = Field(description="An RFC 6901 pointer, or a reference as written, such as one from a hit.")


class _Expand(Frozen):
    pointer: str = Field(description="An RFC 6901 pointer, or a reference as written.")
    depth: int | None = Field(default=None, description="The references to follow at most, from 0.")


class _ListValues(Frozen):
    key: str = Field(description="A key of search_options, or a place of one written <owner>.<key>.")
    prefix: str | None = Field(default=None, description="Only the values that start with it.")


class _NoArguments(Frozen):
    pass


class _Object(RootModel[dict[str, JsonValue]]):
    """The arguments of search or aggregate, whose own JSON Schema checks them."""


class _Tool(NamedTuple):
    spec: ToolSpec
    is_measured: bool
    model: type[BaseModel]
    run: Callable[[dict[str, JsonValue]], str]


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
    keys = [f"{key}: {count}" for key, count in options.keys.items()]
    total = sum(len(items) for _, items, _, _ in first) + len(places) + len(keys)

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
    """The specs and the calls of one retriever. The measured tools rank with `index` over the primary units listed in
    `primary`, and filter them by the values `declared` holds, as (argument name, value, unit pointer) rows."""

    def __init__(
        self,
        mapping: AdapterMapping,
        document: JsonValue,
        renderer: Renderer,
        index: Index,
        primary: Sequence[str],
        declared: Sequence[tuple[str, str, str]],
        answers: SchemaTools,
    ) -> None:
        self._mapping = mapping
        self._document = document
        self._renderer = renderer
        self._index = index
        self._primary = primary
        self._answers = answers
        self._admitted: dict[str, dict[str, set[str]]] = {name: {} for name in mapping.tools.filters}
        for name, value, pointer in declared:
            self._admitted[name].setdefault(value.casefold(), set()).add(pointer)
        self._types = [renderer.units[pointer].type for pointer in primary]
        self._type_of = dict(zip(primary, self._types, strict=True))
        self._is_several = len(mapping.primary_unit_types) > 1
        self._unit = "unit" if self._is_several else mapping.primary_unit_type
        self._find_name, self._get_name = (
            (FIND_UNIT, GET_UNIT) if self._is_several else (mapping.tools.find, mapping.tools.get)
        )

    def _read_type(self, arguments: dict[str, JsonValue]) -> frozenset[str] | None:
        """The type a call names, None when it names none. A type that is not a primary unit type is the call's error."""
        asked = arguments.get("type") if self._is_several else None
        if asked is None:
            return None
        try:
            return self._mapping.require_primary([str(asked)])
        except ValueError as refused:
            raise ToolError(str(refused)) from refused

    @cached_property
    def _tools(self) -> dict[str, _Tool]:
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
            __base__=Frozen,
            query=(str, Field(description=f"What the {unit} does, in words.")),
            **type_argument,
            **{name: (str | None, Field(default=None, description=f.description)) for name, f in names.filters.items()},
        )
        get = create_model(
            "Get",
            __base__=Frozen,
            id=(str, Field(description=f"{_article(unit).capitalize()} {unit} id from a list of {plural}.")),
            **type_argument,
        )
        expand = create_model(
            "Expand",
            __base__=Frozen,
            pointer=(str, Field(description="A JSON pointer to a component, as written in a reference.")),
        )
        search = create_model("Search", __base__=Frozen, query=(str, Field(description="Words to search for.")))
        measured = [
            (self._find_name, f"Find the {plural} that match a description, best first.", find, self._find),
            (self._get_name, f"Read one {unit}.", get, self._get),
            ("expand_ref", f"Read one component that {_article(unit)} {unit} refers to.", expand, self._expand_ref),
            ("search_text", f"Find the {plural} whose text contains the given words.", search, self._search_text),
        ]
        options = self._answers.search_options()
        schema = [
            (
                "search",
                (
                    "Search the keys and values of the document. A hit is a part of it with what matched, as a pruned tree. "
                    "Give a keyword, a jsonpath, a filter or a link; every argument given must match in a hit. A filter tests a "
                    "key's value (equals, in, range with min and max, prefix, exists) or a datatype. search_options and "
                    "list_values say which keys and datatypes exist."
                ),
                _write_search_schema(options),
                _Object,
                self._search,
            ),
            (
                "aggregate",
                (
                    "Count the units a search of the same arguments would return, with no limit; with no keyword, "
                    "jsonpath, filter or link, every primary unit. Give a value (a key or a place of search_options) for the "
                    "number of values, their sum and mean and the percentiles asked (0 to 100, nearest rank, over "
                    "numbers or over strings such as ISO dates, each a value of the document with its pointer), and a "
                    f"group (a key or a place) for that over each of the {TOP_GROUPS} groups with the most units. A unit with two "
                    "group values counts in both groups; a unit is left out only when none of its groups is listed."
                ),
                _write_schema(AGGREGATE_SCHEMA),
                _Object,
                self._aggregate,
            ),
            (
                "get",
                "Read the node at a pointer: its default render, at most 4,000 tokens.",
                _write_schema(_Get.model_json_schema()),
                _Get,
                lambda a: self._answers.get(str(a["pointer"])).text,
            ),
            (
                "expand",
                (
                    "Expand the references of a node, 4,000 tokens at a time. A reference beyond that is left as an "
                    "$omitted stub; expanding its target continues."
                ),
                _write_schema(_Expand.model_json_schema()),
                _Expand,
                self._expand,
            ),
            (
                "list_values",
                (
                    f"List a key's {TOP_VALUES} most frequent values with their counts, how many distinct values it has "
                    "and how many occurrences the rest account for."
                ),
                _write_schema(_ListValues.model_json_schema()),
                _ListValues,
                self._list_values,
            ),
            (
                "search_options",
                (
                    "List the filter keys with their values, the other keys by how often they occur, the places of a key "
                    "that has several, the datatypes and the sorts. A long list is cut; a keyword over keys finds a key "
                    "left out."
                ),
                _write_schema(_NoArguments.model_json_schema()),
                _NoArguments,
                lambda _: _write_options(self._answers.search_options()),
            ),
        ]
        tools = {}
        for name, description, model, run in measured:
            tools[name] = _Tool(ToolSpec(name, description, _write_measured_schema(model)), True, model, run)
        for name, description, parameters, model, run in schema:
            tools[name] = _Tool(ToolSpec(name, description, parameters), False, model, run)
        return tools

    def specs(self, *, measured: bool, schema: bool) -> ToolSpecs:
        found = self._tools.values()
        return ToolSpecs(
            preset="hybrid",
            reply_reader="repair parser",
            measured=tuple(tool.spec for tool in found if measured and tool.is_measured),
            schema=tuple(tool.spec for tool in found if schema and not tool.is_measured),
        )

    def call(self, name: str, arguments: str | Mapping[str, JsonValue], *, measured: bool, schema: bool) -> ToolAnswer:
        """The answer to one call. The measured tools word their errors as P3's do, behind `Error: `, and an
        unknown unit id's goes on to say what an id is; a schema tool's refusal is the retriever method's own message,
        unchanged."""
        tool = self._tools.get(name)
        if tool is None or not (measured if tool.is_measured else schema):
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
            return ToolAnswer(tool.run(checked.model_dump()), False)
        except ToolError as refused:
            return ToolAnswer(f"Error: {refused}", True)
        except ValueError as refused:  # a retriever method's refusal, SearchRefused included
            return ToolAnswer(str(refused), True)
        except (
            RecursionError,
            OverflowError,
        ) as unreadable:  # a value nested too deep
            return _refuse(name, str(unreadable))

    def _find(self, arguments: dict[str, JsonValue]) -> str:
        """Up to 10 units ranked by the dense ranking, among those that meet the filter arguments given."""
        wanted = {name: str(value) for name, value in arguments.items() if name in self._admitted and value}
        types = self._read_type(arguments)
        candidates = {
            position
            for position, pointer in enumerate(self._primary)
            if (types is None or self._types[position] in types)
            and all(pointer in self._admitted[name].get(value.casefold(), ()) for name, value in wanted.items())
        }
        order = order_best_first(self._index.score_dense(str(arguments["query"]))) if candidates else []
        ranked = [position for position in order if position in candidates][:LINES]
        return "\n".join(self._write_stub(position) for position in ranked) or f"No {self._unit}s found."

    def _search_text(self, arguments: dict[str, JsonValue]) -> str:
        """Up to 10 units ranked by bm25-ident over the same view texts. It ranks every unit, one that matches nothing
        last at score 0, and a lexical search does not list those."""
        scores = self._index.score_lexical(str(arguments["query"]))
        ranked = [position for position in order_best_first(scores)[:LINES] if scores[position] > 0]
        return "\n".join(self._write_stub(position) for position in ranked) or f"No {self._unit}s found."

    def _write_stub(self, position: int) -> str:
        pointer = self._primary[position]
        return f"{pointer} {self._renderer.stub(pointer).text}"

    def _get(self, arguments: dict[str, JsonValue]) -> str:
        pointer = pointers.read_pointer(str(arguments["id"]))
        types = self._read_type(arguments)
        if pointer not in self._type_of or types and self._type_of[pointer] not in types:
            example = f" such as {self._primary[0]}" if self._primary else ""
            raise ToolError(
                f"there is no {arguments.get('type') or self._unit} with id {arguments['id']}; an id is a JSON "
                f"pointer{example}, and {self._find_name} and search_text list them"
            )
        return self._renderer.get(pointer).text

    @cached_property
    def _components(self) -> frozenset[str]:
        """The pointers the document's references point at, which is what a $ref or an $omitted marker names."""
        found: set[str] = set()
        pending = [self._document]
        while pending:
            node = pending.pop()
            if isinstance(node, dict):
                reference = node.get(REFERENCE)
                if isinstance(reference, str) and reference.startswith("#"):
                    found.add(pointers.read_pointer(reference))
                pending.extend(node.values())
            elif isinstance(node, list):
                pending.extend(node)
        return frozenset(found)

    def _expand_ref(self, arguments: dict[str, JsonValue]) -> str:
        """One component as the retriever expands it. Only what a reference points at is answered: any other pointer
        would hand back the whole document or a unit's own render."""
        given = str(arguments["pointer"])
        pointer = pointers.read_pointer(given)
        if pointer not in self._components:
            raise ToolError(f"the pointer {given} is not a component {_article(self._unit)} {self._unit} refers to")
        try:
            pointers.resolve(self._document, pointer)
        except LookupError as missing:
            raise ToolError(f"the pointer {given} does not resolve") from missing
        return self._renderer.expand_component(pointer).text

    def _search(self, arguments: dict[str, JsonValue]) -> str:
        return _write_hits(self._answers.search_arguments(arguments))

    def _aggregate(self, arguments: dict[str, JsonValue]) -> str:
        return _write_aggregation(self._answers.aggregate_arguments(arguments))

    def _list_values(self, arguments: dict[str, JsonValue]) -> str:
        prefix = arguments["prefix"]
        return _write_values(self._answers.list_values(str(arguments["key"]), None if prefix is None else str(prefix)))

    def _expand(self, arguments: dict[str, JsonValue]) -> str:
        depth = arguments["depth"]
        return self._answers.expand(str(arguments["pointer"]), None if depth is None else int(str(depth))).text


def _refuse(name: str, problems: str) -> ToolAnswer:
    return ToolAnswer(f"Error: the arguments of {name} are not valid: {problems}", True)


def _write_problems(invalid: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in invalid.errors())


def _article(noun: str) -> str:
    return "an" if noun[:1].lower() in "aeiou" else "a"
