"""Each datatype vocabulary is inlined in the search tool's JSON Schema, or not, by its own size (core-promotion spec,
requirement 63): one over 20 values leaves the other's enum in place, and the schema still accepts its datatypes.

Every field of Item has a format or is a plain integer, so `array`, `boolean` and `object` can only come from the
metaschema. `string` and `integer` are datatypes of both vocabularies.
"""

import json

import pytest
from jsonschema import Draft202012Validator

from jsonrag.openapi_retrievers import OpenAPI30Retriever

FORMATS = [f"format{number:02d}" for number in range(30)]


def build(formats):
    """A retriever of a document with the number given of payload formats, beside the datatypes string and integer."""
    fields = {f"field{number:02d}": {"type": "string", "format": FORMATS[number]} for number in range(formats)}
    document = {
        "openapi": "3.0.3",
        "info": {"title": "Items", "version": "1.0.0"},
        "paths": {"/items": {"get": {"tags": ["items"], "responses": {"200": {"description": "Done"}}}}},
        "components": {
            "schemas": {
                "Item": {
                    "properties": {
                        **fields,
                        "size": {"type": "integer"},
                        # The metaschema declares maxLength an integer.
                        "code": {"type": "string", "maxLength": 5},
                    }
                }
            }
        },
    }
    return OpenAPI30Retriever(json.dumps(document))


def read_search_schema(retriever):
    (search,) = [spec for spec in retriever.tool_specs(measured=False).schema if spec.name == "search"]
    return search.parameters


def list_enums(node):
    """Every enum in a JSON Schema, as the list it is."""
    if isinstance(node, dict):
        found = [list(node["enum"])] if isinstance(node.get("enum"), list | tuple) else []
        return found + [enum for child in node.values() for enum in list_enums(child)]
    if isinstance(node, list | tuple):
        return [enum for child in node for enum in list_enums(child)]
    return []


@pytest.fixture(scope="module")
def many_formats():
    """A retriever whose payload vocabulary is over 20 and whose metaschema vocabulary is not."""
    return build(30)


def test_vocabulary_within_20_is_inlined_beside_one_over_20(many_formats):
    (metaschema,) = [types for types in many_formats.search_options().datatypes.values() if "format00" not in types]
    inlined = {value for enum in list_enums(read_search_schema(many_formats)) for value in enum}
    assert (len(metaschema) <= 20, {"array", "object"} <= set(metaschema)) == (True, True)
    assert (set(metaschema) - inlined, inlined & set(FORMATS)) == (set(), set())


@pytest.mark.parametrize(
    "datatype",
    [
        pytest.param("format29", id="of-the-vocabulary-over-20"),
        pytest.param("array", id="of-the-vocabulary-within-20"),
        pytest.param("string", id="of-both"),
    ],
)
def test_search_schema_accepts_a_datatype_of_either_vocabulary(many_formats, datatype):
    validator = Draft202012Validator(read_search_schema(many_formats))
    errors = validator.iter_errors({"filters": [{"datatype": datatype}]})
    assert [error.message for error in errors] == []


@pytest.mark.parametrize(
    "formats",
    [
        pytest.param(2, id="both-within-20"),
        pytest.param(30, id="one-over-20"),
    ],
)
def test_no_enum_lists_a_value_twice(formats):
    enums = list_enums(read_search_schema(build(formats)))
    repeated = [enum for enum in enums if len(enum) != len(set(enum))]
    assert (repeated, any({"string", "integer"} <= set(enum) for enum in enums)) == ([], True)
