"""How a walk over references expands them: the revisit rule (core-promotion spec, requirements 8 and 39).

A target is inlined once per unit. A reference back to a target on the current path is marked $circular, one to a target
inlined elsewhere $seen, and one the walk does not follow is left as written.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever

DOG = {"$ref": "#/components/schemas/Dog"}
OWNER = {"$ref": "#/components/schemas/Owner"}
PEDIGREE = {"$ref": "#/components/schemas/Pedigree"}

INLINED_DOG = {"type": "object", "properties": {"name": {"type": "string"}}}

SCHEMAS = {
    "Dog": INLINED_DOG,
    "Owner": {
        "type": "object",
        "description": "Owner of record",
        "properties": {"kennel": {"$ref": "#/components/schemas/Kennel"}},
    },
    "Kennel": {"type": "object", "description": "Licensed kennel", "properties": {"owner": OWNER}},
    "Pedigree": {"type": "object", "properties": {"sire": PEDIGREE}},
}


def answered(schema):
    return {"200": {"description": "Done", "content": {"application/json": {"schema": schema}}}}


def read_schema(operation):
    return operation["responses"]["200"]["content"]["application/json"]["schema"]


def two(first, second):
    return {"type": "object", "properties": {"first": first, "second": second}}


@pytest.fixture
def build_answering(change_document):
    """Build a retriever whose GET /pets answers with the schema given."""

    def build(schema):
        changes = {("paths", "/pets", "get", "responses"): answered(schema), ("components", "schemas"): SCHEMAS}
        return OpenAPI30Retriever(json.dumps(change_document("3.0", changes)))

    return build


@pytest.mark.parametrize(
    ("written", "expanded"),
    [
        pytest.param(two(DOG, DOG), two(INLINED_DOG, {"$seen": "#/components/schemas/Dog"}), id="seen"),
        pytest.param(
            two(PEDIGREE, PEDIGREE),
            two(
                {"type": "object", "properties": {"sire": {"$circular": "#/components/schemas/Pedigree"}}},
                {"$seen": "#/components/schemas/Pedigree"},
            ),
            id="circular-then-seen",
        ),
        pytest.param(
            OWNER,
            {
                "type": "object",
                "description": "Owner of record",
                "properties": {
                    "kennel": {
                        "type": "object",
                        "description": "Licensed kennel",
                        "properties": {"owner": {"$circular": "#/components/schemas/Owner"}},
                    }
                },
            },
            id="circular-through-another-schema",
        ),
        pytest.param(
            {"$ref": "#/components/schemas/Missing"}, {"$ref": "#/components/schemas/Missing"}, id="unresolved"
        ),
        pytest.param({"$ref": "common.yaml#/Dog"}, {"$ref": "common.yaml#/Dog"}, id="another-document"),
        pytest.param(
            {"$ref": "#/paths/~1pets/get/parameters/0/schema"}, {"type": "integer"}, id="escaped-pointer-through-a-list"
        ),
        pytest.param({"type": "object", "x-sample": DOG}, {"type": "object", "x-sample": DOG}, id="extension"),
        pytest.param(
            {"type": "object", "properties": {"x-dog": DOG}},
            {"type": "object", "properties": {"x-dog": INLINED_DOG}},
            id="property-named-like-an-extension",
        ),
        pytest.param(
            {"type": "object", "properties": {"$ref": DOG}},
            {"type": "object", "properties": {"$ref": INLINED_DOG}},
            id="property-named-ref",
        ),
    ],
)
def test_reference_expands_under_the_revisit_rule(build_answering, written, expanded):
    assert read_schema(build_answering(written).get("/paths/~1pets/get").value) == expanded


def test_keys_beside_a_reference_stay_beside_the_inlined_target(change_document):
    changes = {
        ("paths", "/pets", "get", "responses"): answered({**DOG, "description": "The adopted dog"}),
        ("components", "schemas"): SCHEMAS,
    }
    retriever = OpenAPI31Retriever(json.dumps(change_document("3.1", changes)))
    assert read_schema(retriever.get("/paths/~1pets/get").value) == {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "description": "The adopted dog",
    }


def test_each_operation_of_a_path_item_expands_the_shared_schema(change_document):
    # Each operation is a unit the walk reaches without passing through a reference, so each starts afresh.
    changes = {
        ("paths", "/pets"): {"get": {"responses": answered(DOG)}, "delete": {"responses": answered(DOG)}},
        ("components", "schemas"): SCHEMAS,
    }
    path_item = OpenAPI30Retriever(json.dumps(change_document("3.0", changes))).get("/paths/~1pets").value
    assert (read_schema(path_item["get"]), read_schema(path_item["delete"])) == (INLINED_DOG, INLINED_DOG)


@pytest.mark.parametrize("keys", [("parameters", "get"), ("get", "parameters")], ids=["own-first", "operation-first"])
def test_path_item_and_its_operation_each_inline_the_shared_parameter(change_document, keys):
    shared = [{"$ref": "#/components/parameters/Limit"}]
    limit = {"name": "limit", "in": "query", "schema": {"type": "integer"}}
    members = {"parameters": shared, "get": {"parameters": shared, "responses": {"200": {"description": "Done"}}}}
    changes = {
        ("paths", "/pets"): {key: members[key] for key in keys},
        ("components", "parameters"): {"Limit": limit},
    }
    path_item = OpenAPI30Retriever(json.dumps(change_document("3.0", changes))).get("/paths/~1pets").value
    assert (path_item["parameters"], path_item["get"]["parameters"]) == ([limit], [limit])


@pytest.mark.parametrize(
    "keys", [("webhooks", "components"), ("components", "webhooks")], ids=["root-first", "component-first"]
)
def test_root_and_a_component_each_inline_the_shared_schema_once(keys):
    # A webhook is no unit, so its references are the root unit's own; the component Pair is a unit nested in the root.
    members = {
        "webhooks": {"newPair": {"post": {"responses": answered(two(DOG, DOG))}}},
        "components": {"schemas": {"Dog": INLINED_DOG, "Pair": two(DOG, DOG)}},
    }
    document = {"openapi": "3.1.0", "info": {"title": "Pet events", "version": "1.0.0"}}
    document.update((key, members[key]) for key in keys)
    root = OpenAPI31Retriever(json.dumps(document)).get("").value
    once = two(INLINED_DOG, {"$seen": "#/components/schemas/Dog"})
    assert (read_schema(root["webhooks"]["newPair"]["post"]), root["components"]["schemas"]["Pair"]) == (once, once)


CYCLE_WALKS = [
    pytest.param("get", "/paths/~1pets/get", id="get-operation"),
    pytest.param("expand", "/paths/~1pets/get", id="expand-operation"),
    pytest.param("get", "/components/schemas/Owner", id="get-schema"),
    pytest.param("expand", "/components/schemas/Owner", id="expand-schema"),
]


@pytest.mark.parametrize(("method", "pointer"), CYCLE_WALKS)
def test_walk_over_a_cycle_stops_at_the_revisit(build_answering, method, pointer):
    text = getattr(build_answering(OWNER), method)(pointer).text
    assert (text.count("$circular"), text.count("Licensed kennel")) == (1, 1)


@pytest.mark.parametrize("method", ["get", "expand"])
def test_densely_cyclic_schemas_are_each_inlined_once(change_document, method):
    # Ten schemas that each reference all ten: without the targets inlined elsewhere the walk has 10! paths.
    names = [f"Node{number}" for number in range(10)]
    everyone = {name: {"$ref": f"#/components/schemas/{name}"} for name in names}
    schemas = {name: {"type": "object", "description": f"About {name}.", "properties": everyone} for name in names}
    changes = {
        ("paths", "/pets", "get", "responses"): answered({"$ref": "#/components/schemas/Node0"}),
        ("components", "schemas"): schemas,
    }
    retriever = OpenAPI30Retriever(json.dumps(change_document("3.0", changes)))
    text = getattr(retriever, method)("/paths/~1pets/get").text
    assert [text.count(f"About {name}.") for name in names] == [1] * 10
