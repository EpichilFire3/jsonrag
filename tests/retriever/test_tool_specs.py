"""The tool specs a retriever emits: the preset, the reply reader, the two sets and what their JSON Schemas inline.

The tests do not pin where in a schema an enum sits: they read every enum of a tool spec and compare the values.
"""

import dataclasses
import json

import pytest
from jsonschema import Draft202012Validator
from matching_fixtures import count

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.tools import ToolSpec

DONE = {"200": {"description": "Done"}}
TAGS = [f"tag{number:02d}" for number in range(60)]
FORMATS = [f"format{number:02d}" for number in range(40)]

MEASURED = ["expand_ref", "find_operations", "get_operation", "search_text"]
SCHEMA = ["aggregate", "expand", "get", "list_values", "search", "search_options"]
# The preset's seven tools are the measured four and these three of the schema set.
PRESET_SCHEMA = ["aggregate", "list_values", "search"]


def build(tags=1, formats=1, notes=0):
    """A retriever of a document with GET and POST, the numbers given of tags, of payload formats and of `x-note` keys,
    and the key `x-size` with two values. Every field is a string, so the payload datatypes are the formats and one."""
    read = {
        "operationId": "readItems",
        "tags": TAGS[:tags],
        "x-size": ["small", "large"],
        **{f"x-note{number:02d}": "some text" for number in range(notes)},
        "responses": DONE,
    }
    fields = {f"field{number:02d}": {"type": "string", "format": FORMATS[number]} for number in range(formats)}
    document = {
        "openapi": "3.0.3",
        "info": {"title": "Items", "version": "1.0.0"},
        "paths": {"/items": {"get": read, "post": {"operationId": "addItem", "responses": DONE}}},
        "components": {"schemas": {"Item": {"properties": fields}}},
    }
    return OpenAPI30Retriever(json.dumps(document))


def walk(node):
    """Every object in a JSON value."""
    if isinstance(node, dict):
        yield node
    children = node.values() if isinstance(node, dict) else node if isinstance(node, list | tuple) else ()
    for child in children:
        yield from walk(child)


def list_enums(specs):
    """The values of every enum in the specs' parameters, one set per enum."""
    return {
        frozenset(node["enum"])
        for spec in (*specs.measured, *specs.schema)
        for node in walk(spec.parameters)
        if isinstance(node.get("enum"), list | tuple)
    }


def list_enums_holding(specs, values):
    """The enums that hold any of the values."""
    return {enum for enum in list_enums(specs) if enum & set(values)}


@pytest.fixture(scope="module")
def items():
    return build()


@pytest.fixture(scope="module")
def search_schema(items):
    """A validator of the search tool's arguments."""
    (search,) = [spec for spec in items.tool_specs().schema if spec.name == "search"]
    return Draft202012Validator(search.parameters)


def test_specs_name_the_hybrid_preset_and_the_repair_parser(items):
    specs = items.tool_specs()
    assert (specs.preset, specs.reply_reader) == ("hybrid", "repair parser")


@pytest.mark.parametrize(
    ("flags", "measured", "schema"),
    [
        pytest.param({"schema": True}, MEASURED, SCHEMA, id="both"),
        pytest.param({"schema": False}, MEASURED, PRESET_SCHEMA, id="measured"),
        pytest.param({"measured": False, "schema": True}, [], SCHEMA, id="schema"),
        pytest.param({"measured": False, "schema": False}, [], [], id="neither"),
    ],
)
def test_caller_enables_either_set_both_or_neither(items, flags, measured, schema):
    specs = items.tool_specs(**flags)
    assert (sorted(spec.name for spec in specs.measured), sorted(spec.name for spec in specs.schema)) == (
        measured,
        schema,
    )


def test_spec_has_three_fields():
    assert [field.name for field in dataclasses.fields(ToolSpec)] == ["name", "description", "parameters"]


@pytest.mark.parametrize("name", [*MEASURED, *SCHEMA])
def test_every_spec_describes_an_object_of_arguments(items, name):
    specs = items.tool_specs(schema=True)
    (spec,) = [spec for spec in (*specs.measured, *specs.schema) if spec.name == name]
    Draft202012Validator.check_schema(spec.parameters)
    assert (spec.parameters["type"], spec.description.strip() != "") == ("object", True)


def find_preset_spec(items, name):
    """The spec of one of the preset's seven tools."""
    specs = items.tool_specs(schema=False)
    (spec,) = [spec for spec in (*specs.measured, *specs.schema) if spec.name == name]
    return spec


@pytest.mark.parametrize("name", [*MEASURED, *PRESET_SCHEMA])
def test_preset_tool_description_says_when_to_use_the_tool(items, name):
    # Spec item 9: "Each tool description says when to use the tool."
    description = find_preset_spec(items, name).description.lower()
    assert (len(description) > len(name), "when" in description or "use" in description) == (True, True), description


def test_aggregate_description_says_it_counts_over_all_of_the_document_where_a_context_holds_only_part(items):
    # Spec item 9's example: "a Context holds only part of the document and aggregate counts over all of it".
    description = find_preset_spec(items, "aggregate").description.lower()
    stated = {word: word in description for word in ("context", "part", "count", "all")}
    assert stated == {"context": True, "part": True, "count": True, "all": True}, description


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        pytest.param("find_operations", {"query", "method", "tag"}, id="find_operations"),
        pytest.param("get_operation", {"id"}, id="get_operation"),
        pytest.param("expand_ref", {"pointer"}, id="expand_ref"),
        pytest.param("search_text", {"query"}, id="search_text"),
        pytest.param(
            "search",
            {"keyword", "scope", "jsonpath", "filters", "within", "sort", "limit", "links_to", "linked_from"},
            id="search",
        ),
        pytest.param("get", {"pointer"}, id="get"),
        pytest.param("expand", {"pointer", "depth"}, id="expand"),
        pytest.param("list_values", {"key", "prefix"}, id="list_values"),
        pytest.param("search_options", set(), id="search_options"),
    ],
)
def test_tool_takes_the_arguments_of_what_it_calls(items, name, arguments):
    specs = items.tool_specs(schema=True)
    (spec,) = [spec for spec in (*specs.measured, *specs.schema) if spec.name == name]
    assert set(spec.parameters.get("properties", {})) == arguments


@pytest.mark.parametrize(
    ("tags", "enums"),
    [
        pytest.param(20, {frozenset(TAGS[:20])}, id="20-values"),
        pytest.param(21, set(), id="21-values"),
    ],
)
def test_tag_values_are_inlined_only_up_to_20(tags, enums):
    specs = build(tags=tags).tool_specs(measured=False, schema=True)
    assert list_enums_holding(specs, TAGS) == enums


@pytest.mark.parametrize(
    ("formats", "inlined"),
    [
        pytest.param(19, FORMATS[:19], id="20-datatypes"),
        pytest.param(20, [], id="21-datatypes"),
    ],
)
def test_payload_formats_are_inlined_only_up_to_20_datatypes(formats, inlined):
    # The payload vocabulary is the formats and `string`.
    enums = list_enums(build(formats=formats).tool_specs(measured=False, schema=True))
    assert sorted(frozenset().union(*enums) & set(FORMATS)) == inlined


def test_methods_inlined_are_the_ones_the_document_holds(items):
    enums = list_enums_holding(items.tool_specs(measured=False, schema=True), ["GET", "POST", "PUT", "PATCH", "DELETE"])
    assert enums == {frozenset({"GET", "POST"})}


def test_undeclared_key_with_two_values_is_not_inlined(items):
    assert list_enums_holding(items.tool_specs(), ["small", "large"]) == set()


@pytest.mark.parametrize(
    "condition",
    [
        pytest.param({"key": "x-size", "equals": "small"}, id="string"),
        pytest.param({"key": "x-size", "equals": 1.5}, id="number"),
        pytest.param({"key": "x-size", "equals": True}, id="boolean"),
        pytest.param({"key": "x-size", "in": ["small", 5, False]}, id="in"),
        pytest.param({"key": "x-size", "range": {"min": "a"}}, id="range-with-one-bound"),
        pytest.param({"key": "x-size", "range": {"min": 1, "max": 5}}, id="range-with-both-bounds"),
        pytest.param({"key": "x-size", "prefix": "sm"}, id="prefix"),
        pytest.param({"key": "x-size", "exists": True}, id="exists"),
        pytest.param({"key": "method", "equals": "GET"}, id="inlined-value"),
        # `string` is a datatype of both vocabularies.
        pytest.param({"datatype": "string"}, id="datatype-without-a-key"),
        pytest.param({"key": "field00", "datatype": "string"}, id="datatype-with-a-key"),
    ],
)
def test_search_schema_accepts_the_filter(search_schema, condition):
    assert [error.message for error in search_schema.iter_errors({"filters": [condition]})] == []


def test_search_schema_refuses_an_object_as_a_filter_value(search_schema):
    assert search_schema.is_valid({"filters": [{"key": "x-size", "equals": {"size": "small"}}]}) is False


def test_schema_set_size_stays_constant_as_the_document_grows():
    sizes = [
        sum(count(json.dumps(dataclasses.asdict(spec))) for spec in retriever.tool_specs().schema)
        for retriever in (build(tags=21, formats=21), build(tags=60, formats=40, notes=50))
    ]
    assert sizes[0] == sizes[1]


def test_omitted_key_is_in_no_enum(change_document, list_coercions):
    # Neither key is one OAS 3.0 allows there. Read as an operation, `fetch` would add a method and a tag.
    fetch = {"tags": ["ghost"], "responses": DONE}
    document = change_document(
        "3.0", {("paths", "/pets", "fetch"): fetch, ("paths", "/pets", "get", "cache"): {"ttl": 60}}
    )
    retriever = OpenAPI30Retriever(json.dumps(document))
    omitted = [pointer for pointer, _, coerced in list_coercions(retriever) if coerced == "omitted"]
    inlined = frozenset().union(*list_enums(retriever.tool_specs()))
    assert (omitted, "GET" in inlined) == (["/paths/~1pets/fetch", "/paths/~1pets/get/cache"], True)
    assert sorted(inlined & {"fetch", "FETCH", "ghost", "cache", "ttl"}) == []
