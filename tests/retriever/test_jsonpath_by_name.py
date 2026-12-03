"""A JSONPath of the form `$..name` gives every member of that name, each pointer once and in document order, a reference by
where its chain ends (core-promotion spec, requirements 78 and 88).

In SHOP the responses of an operation stand before its parameters, so the order in which references are met is not the
document order of their targets.
"""

import json

import pytest

from jsonrag import OpenAPI30Retriever
from jsonrag.search import find_pointers


def reference(name):
    return {"$ref": f"#/components/schemas/{name}"}


def answer(schema):
    return {"description": "Done", "content": {"application/json": {"schema": schema}}}


SHOP = {
    "openapi": "3.0.3",
    "info": {"title": "Shop", "version": "1.0.0"},
    "paths": {
        "/pets": {
            "get": {
                "responses": {"200": answer(reference("Pet")), "201": answer(reference("Pet"))},
                "parameters": [{"name": "breed", "in": "query", "schema": {"type": "string"}}],
            },
            "post": {"responses": {"200": answer(reference("Pet"))}},
        }
    },
    "components": {"schemas": {"Pet": {"type": "object"}}},
}
SHOP_SCHEMAS = ["/paths/~1pets/get/parameters/0/schema", "/components/schemas/Pet"]


@pytest.fixture(scope="module")
def shop():
    return OpenAPI30Retriever(json.dumps(SHOP))


def test_name_path_gives_each_target_once_in_document_order(shop):
    assert shop.find_pointers("$..schema") == SHOP_SCHEMAS


def test_search_by_a_name_path_matches_the_same_pointers(shop):
    hits = shop.search(jsonpath="$..schema")
    assert sorted(match for hit in hits for match in hit.matches) == sorted(SHOP_SCHEMAS)


SCHEMAS = {
    "Pet": {"type": "object"},
    "Alias": reference("Pet"),
    "Loop": reference("Loop"),
    "There": reference("Back"),
    "Back": reference("There"),
}
LIMIT_SCHEMA = "/paths/~1pets/get/parameters/0/schema"
OWN_PLACE = "/paths/~1pets/get/responses/200/content/application~1json/schema"


@pytest.mark.parametrize(
    ("location", "value", "pointer"),
    [
        pytest.param("responses", {"200": answer(reference("Alias"))}, "/components/schemas/Pet", id="chain"),
        pytest.param("responses", {"200": answer(reference("Missing"))}, OWN_PLACE, id="does-not-resolve"),
        pytest.param("responses", {"200": answer({"$ref": "common.yaml#/Pet"})}, OWN_PLACE, id="another-document"),
        pytest.param("responses", {"200": answer(reference("Loop"))}, OWN_PLACE, id="leads-to-itself"),
        pytest.param("responses", {"200": answer(reference("There"))}, OWN_PLACE, id="leads-back-through-another"),
        pytest.param(
            "x-sample", {"schema": reference("Pet")}, "/paths/~1pets/get/x-sample/schema", id="inside-an-extension"
        ),
    ],
)
def test_member_that_is_a_reference_is_given_by_where_its_chain_ends(change_document, location, value, pointer):
    changes = {("components", "schemas"): SCHEMAS, ("paths", "/pets", "get", location): value}
    retriever = OpenAPI30Retriever(json.dumps(change_document("3.0", changes)))
    assert retriever.find_pointers("$..schema") == [LIMIT_SCHEMA, pointer]


def test_ref_path_gives_only_names_and_plain_data(change_document):
    changes = {
        ("paths", "/pets", "get", "x-link"): reference("Pet"),
        ("paths", "/pets", "get", "responses"): {"200": answer(reference("Label"))},
        ("components", "schemas"): {
            "Pet": {"type": "object"},
            "Label": {"properties": {"$ref": {"type": "string"}, "pet": reference("Pet")}},
        },
    }
    retriever = OpenAPI30Retriever(json.dumps(change_document("3.0", changes)))
    assert retriever.find_pointers("$..['$ref']") == [
        "/paths/~1pets/get/x-link/$ref",
        "/components/schemas/Label/properties/$ref",
    ]


@pytest.mark.parametrize(
    ("document", "path", "pointers"),
    [
        pytest.param(
            {"a": {"name": None}, "b": [{"name": 0}, {"name": False}], "name": ""},
            "$..name",
            ["/a/name", "/b/0/name", "/b/1/name", "/name"],
            id="null-zero-false-and-empty",
        ),
        pytest.param({"name": {"name": 1}}, "$..name", ["/name", "/name/name"], id="inside-a-match"),
        pytest.param({"a/b~c": 1}, "$..['a/b~c']", ["/a~1b~0c"], id="escaped"),
        pytest.param({"a": 1}, "$..name", [], id="absent"),
        pytest.param({"a": "name"}, "$..name", [], id="a-value-is-not-a-name"),
        pytest.param(
            {"site": {"$ref": "#/target", "note": "Beside it"}, "target": {"size": 3}},
            "$..note",
            ["/site/note"],
            id="beside-a-reference",
        ),
        pytest.param(
            {"one": {"$ref": "#/target"}, "two": {"$ref": "#/target"}, "target": {"size": 3}},
            "$..size",
            ["/target/size"],
            id="behind-two-references",
        ),
    ],
)
def test_name_path_finds_members_of_any_value_at_any_depth(document, path, pointers):
    assert find_pointers(document, path) == pointers


@pytest.mark.parametrize(
    "document",
    [
        pytest.param({"a": {"name": {"$ref": "#/b"}}, "b": 5}, id="one-reference"),
        pytest.param({"a": {"name": {"$ref": "#/c"}}, "b": 5, "c": {"$ref": "#/b"}}, id="chain-of-two"),
    ],
)
def test_member_whose_reference_ends_at_a_scalar_is_given_by_the_scalar_in_every_form(document):
    paths = ("$..name", "$.a.name", "$.*.name")
    assert [(path, find_pointers(document, path)) for path in paths] == [(path, ["/b"]) for path in paths]


@pytest.mark.parametrize(
    ("document", "pointers"),
    [
        pytest.param(
            {"z0": 5, "a": {"name": {"$ref": "#/z0"}}, "b": {"name": 1}},
            ["/z0", "/b/name"],
            id="a-target-and-a-member",
        ),
        pytest.param(
            {"x": 1, "y": 2, "a": {"name": {"$ref": "#/y"}}, "b": {"name": {"$ref": "#/x"}}},
            ["/x", "/y"],
            id="two-targets-met-in-the-other-order",
        ),
    ],
)
def test_name_path_gives_scalar_targets_in_document_order(document, pointers):
    assert find_pointers(document, "$..name") == pointers


def test_name_path_has_no_node_limit():
    # The limit every other path has is 2,000,000 nodes.
    assert find_pointers({"rest": [0] * 2_000_001, "name": 1}, "$..name") == ["/name"]
