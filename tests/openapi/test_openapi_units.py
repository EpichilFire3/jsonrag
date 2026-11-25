"""The OpenAPI adapter's unit records: a unit for every operation, path item, component schema (2.0
definitions included), reusable parameter and reusable response plus one spec card; ids that are
the document URI plus an RFC 6901 pointer into the original document, with the display name apart;
empty containers kept as leaves; path-level parameters and servers inherited by operations under
OpenAPI's override rule; and the family's key sets read as data (.spec/p1-harness-core.md, requirements 2 to 6; ticket criteria 2, 3
and 4).

Leaf classes follow the key sets the adapter serves: a leaf whose nearest object key is a filterable
key is held in `filterable` with class F, an embeddable key in `text` with class T, any other key in
`other` with class V.
"""

import pytest

from jsonrag.openapi import OpenApiAdapter

SHA = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
INFO = {"title": "Pets", "version": "1.0.0"}

U2 = "petstore-2.0.json"
U3 = "petstore-3.0.json"
PET_ID_3 = U3 + "#/paths/~1pets~1{petId}"
SHOW_3 = PET_ID_3 + "/get"

PARAMETERS_URI = "inherit-parameters.json"
PARAMETERS_PATH_ITEM = PARAMETERS_URI + "#/paths/~1pets~1{petId}"
PARAMETERS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {
        "/pets/{petId}": {
            "parameters": [
                {
                    "name": "petId",
                    "in": "path",
                    "required": True,
                    "description": "The pet to act on",
                    "schema": {"type": "string"},
                }
            ],
            "get": {"operationId": "showPet", "responses": {"200": {"description": "The pet"}}},
            "delete": {"operationId": "deletePet", "responses": {"204": {"description": "Deleted"}}},
        }
    },
}

SERVERS_URI = "inherit-servers.json"
SERVERS_PATH_ITEM = SERVERS_URI + "#/paths/~1pets"
SERVERS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {
        "/pets": {
            "servers": [{"url": "https://eu.petstore.example.test/v1", "description": "EU region"}],
            "get": {"operationId": "listPets", "responses": {"200": {"description": "Pets"}}},
        }
    },
}

FALSY_URI = "falsy-values.json"
FALSY_DOCUMENT = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {
        "/pets": {
            "get": {
                "summary": "",
                "deprecated": False,
                "x-rate-limit": 0,
                "x-note": None,
                "responses": {"200": {"description": "Pets"}},
            }
        }
    },
}

ESCAPES_URI = "escapes.json"
ESCAPES_DOCUMENT = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {"/archive/~old": {"get": {"responses": {"200": {"description": "Old pets"}}}}},
}


def build(document, uri):
    return OpenApiAdapter().build(document, uri, SHA)


def records_by_id(graph):
    return {record.id: record.model_dump(mode="json") for record in graph.units}


def sorted_inherited(record):
    return sorted(record["inherited"], key=lambda value: value["path"])


def test_3_0_document_yields_a_unit_per_operation_path_item_component_and_one_spec_card(golden_document):
    graph = build(golden_document("petstore-3.0.json"), U3)
    assert {record.id: record.type for record in graph.units} == {
        U3 + "#": "spec_card",
        U3 + "#/paths/~1pets": "path_item",
        U3 + "#/paths/~1pets/get": "operation",
        U3 + "#/paths/~1pets/post": "operation",
        PET_ID_3: "path_item",
        SHOW_3: "operation",
        U3 + "#/components/schemas/Pet": "schema",
        U3 + "#/components/parameters/Limit": "parameter",
        U3 + "#/components/responses/NotFound": "response",
    }


def test_2_0_units_keep_pointers_into_the_original_2_0_document(golden_document):
    graph = build(golden_document("petstore-2.0.json"), U2)
    assert {record.id: record.type for record in graph.units} == {
        U2 + "#": "spec_card",
        U2 + "#/paths/~1pets": "path_item",
        U2 + "#/paths/~1pets/get": "operation",
        U2 + "#/paths/~1pets/post": "operation",
        U2 + "#/paths/~1pets~1{petId}": "path_item",
        U2 + "#/paths/~1pets~1{petId}/get": "operation",
        U2 + "#/definitions/Pet": "schema",
        U2 + "#/parameters/Limit": "parameter",
        U2 + "#/responses/NotFound": "response",
    }


def test_operation_and_schema_display_names_stay_apart_from_their_ids(golden_document):
    graph = build(golden_document("petstore-3.0.json"), U3)
    named = {record.id: record.display_name for record in graph.units if record.type in {"operation", "schema"}}
    assert named == {
        U3 + "#/paths/~1pets/get": "GET /pets",
        U3 + "#/paths/~1pets/post": "POST /pets",
        SHOW_3: "GET /pets/{petId}",
        U3 + "#/components/schemas/Pet": "schema:Pet",
    }


def test_unit_id_escapes_tilde_and_slash_in_path_keys():
    graph = build(ESCAPES_DOCUMENT, ESCAPES_URI)
    assert sorted(record.id for record in graph.units) == [
        "escapes.json#",
        "escapes.json#/paths/~1archive~1~0old",
        "escapes.json#/paths/~1archive~1~0old/get",
    ]


def test_operation_declaring_empty_security_holds_it_as_an_empty_array_leaf(golden_document):
    record = records_by_id(build(golden_document("petstore-3.0.json"), U3))[SHOW_3]
    assert ("/security", []) in record["other"].items()


def test_response_with_empty_schema_holds_it_as_an_empty_object_leaf(golden_document):
    record = records_by_id(build(golden_document("petstore-3.0.json"), U3))[SHOW_3]
    assert ("/responses/200/content/application~1json/schema", {}) in record["other"].items()


def test_zero_false_empty_string_and_null_are_held_as_values():
    record = records_by_id(build(FALSY_DOCUMENT, FALSY_URI))["falsy-values.json#/paths/~1pets/get"]
    assert (record["filterable"], record["text"], record["other"]) == (
        {"/deprecated": False},
        {"/summary": "", "/responses/200/description": "Pets"},
        {"/x-rate-limit": 0, "/x-note": None},
    )


def test_operations_hold_a_path_item_parameter_as_inherited_values():
    records = records_by_id(build(PARAMETERS_DOCUMENT, PARAMETERS_URI))
    expected = sorted(
        [
            {"source": PARAMETERS_PATH_ITEM, "path": "/parameters/0/name", "leaf_class": "V", "value": "petId"},
            {"source": PARAMETERS_PATH_ITEM, "path": "/parameters/0/in", "leaf_class": "F", "value": "path"},
            {"source": PARAMETERS_PATH_ITEM, "path": "/parameters/0/required", "leaf_class": "F", "value": True},
            {
                "source": PARAMETERS_PATH_ITEM,
                "path": "/parameters/0/description",
                "leaf_class": "T",
                "value": "The pet to act on",
            },
            {"source": PARAMETERS_PATH_ITEM, "path": "/parameters/0/schema/type", "leaf_class": "F", "value": "string"},
        ],
        key=lambda value: value["path"],
    )
    assert {
        "get": sorted_inherited(records[PARAMETERS_PATH_ITEM + "/get"]),
        "delete": sorted_inherited(records[PARAMETERS_PATH_ITEM + "/delete"]),
    } == {"get": expected, "delete": expected}


def test_operation_holds_path_item_servers_as_inherited_values():
    record = records_by_id(build(SERVERS_DOCUMENT, SERVERS_URI))[SERVERS_PATH_ITEM + "/get"]
    assert sorted_inherited(record) == [
        {"source": SERVERS_PATH_ITEM, "path": "/servers/0/description", "leaf_class": "T", "value": "EU region"},
        {
            "source": SERVERS_PATH_ITEM,
            "path": "/servers/0/url",
            "leaf_class": "V",
            "value": "https://eu.petstore.example.test/v1",
        },
    ]


def test_operation_under_a_path_item_without_parameters_inherits_nothing(golden_document):
    record = records_by_id(build(golden_document("petstore-3.0.json"), U3))[U3 + "#/paths/~1pets/get"]
    assert record["inherited"] == []


# OpenAPI's override rule: an operation does not inherit a path-level parameter it redeclares with the
# same name and in, nor any path-level server when it declares servers of its own, even none. The
# name-and-in match follows local references on both sides; a path-level parameter given as a local
# reference is inherited as that one reference, class R.

OVERRIDE_URI = "override.json"
OVERRIDE_PATH_ITEM = OVERRIDE_URI + "#/paths/~1pets~1{petId}"
OVERRIDE_DOCUMENT = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {
        "/pets/{petId}": {
            "parameters": [
                {"name": "petId", "in": "path", "required": True, "schema": {"type": "string"}},
                {"name": "verbose", "in": "query", "schema": {"type": "boolean"}},
            ],
            "servers": [{"url": "https://pets.example.test"}],
            "get": {
                "parameters": [{"name": "verbose", "in": "query", "schema": {"type": "integer"}}],
                "responses": {"200": {"description": "The pet"}},
            },
            "delete": {
                "parameters": [{"name": "verbose", "in": "header", "schema": {"type": "string"}}],
                "responses": {"204": {"description": "Deleted"}},
            },
            "put": {"servers": [], "responses": {"200": {"description": "Replaced"}}},
        }
    },
}

PET_ID_PARAMETER = [
    {"source": OVERRIDE_PATH_ITEM, "path": "/parameters/0/in", "leaf_class": "F", "value": "path"},
    {"source": OVERRIDE_PATH_ITEM, "path": "/parameters/0/name", "leaf_class": "V", "value": "petId"},
    {"source": OVERRIDE_PATH_ITEM, "path": "/parameters/0/required", "leaf_class": "F", "value": True},
    {"source": OVERRIDE_PATH_ITEM, "path": "/parameters/0/schema/type", "leaf_class": "F", "value": "string"},
]
VERBOSE_PARAMETER = [
    {"source": OVERRIDE_PATH_ITEM, "path": "/parameters/1/in", "leaf_class": "F", "value": "query"},
    {"source": OVERRIDE_PATH_ITEM, "path": "/parameters/1/name", "leaf_class": "V", "value": "verbose"},
    {"source": OVERRIDE_PATH_ITEM, "path": "/parameters/1/schema/type", "leaf_class": "F", "value": "boolean"},
]
PATH_SERVER = [
    {"source": OVERRIDE_PATH_ITEM, "path": "/servers/0/url", "leaf_class": "V", "value": "https://pets.example.test"},
]


def test_operation_redeclaring_a_parameter_with_the_same_name_and_in_does_not_inherit_it():
    record = records_by_id(build(OVERRIDE_DOCUMENT, OVERRIDE_URI))[OVERRIDE_PATH_ITEM + "/get"]
    assert sorted_inherited(record) == PET_ID_PARAMETER + PATH_SERVER


def test_operation_redeclaring_a_parameter_under_another_in_still_inherits_it():
    record = records_by_id(build(OVERRIDE_DOCUMENT, OVERRIDE_URI))[OVERRIDE_PATH_ITEM + "/delete"]
    assert sorted_inherited(record) == PET_ID_PARAMETER + VERBOSE_PARAMETER + PATH_SERVER


def test_operation_declaring_servers_even_none_inherits_no_path_level_server():
    record = records_by_id(build(OVERRIDE_DOCUMENT, OVERRIDE_URI))[OVERRIDE_PATH_ITEM + "/put"]
    assert sorted_inherited(record) == PET_ID_PARAMETER + VERBOSE_PARAMETER


# A parameter with no name and in to read (a reference that dangles or cycles, or one that names neither) overrides
# nothing, so an operation that declares only such parameters still inherits the path-level one.

KEYLESS_URI = "keyless.json"
KEYLESS_PATH_ITEM = KEYLESS_URI + "#/paths/~1pets"
KEYLESS_PARAMETERS = {
    "Loop": {"$ref": "#/components/parameters/Loop"},
    "Nameless": {"in": "query"},
}


@pytest.mark.parametrize(
    "declared",
    [
        pytest.param({"$ref": "#/components/parameters/Missing"}, id="dangling-reference"),
        pytest.param({"$ref": "#/components/parameters/Loop"}, id="cyclic-reference"),
        pytest.param({"$ref": "#/components/parameters/Nameless"}, id="reference-to-a-nameless-parameter"),
    ],
)
def test_operation_declaring_a_parameter_with_no_key_still_inherits_the_path_level_one(declared):
    document = {
        "openapi": "3.0.3",
        "info": INFO,
        "paths": {
            "/pets": {
                "parameters": [{"name": "verbose", "in": "query"}],
                "get": {"parameters": [declared], "responses": {"200": {"description": "Pets"}}},
            }
        },
        "components": {"parameters": KEYLESS_PARAMETERS},
    }
    record = records_by_id(build(document, KEYLESS_URI))[KEYLESS_PATH_ITEM + "/get"]
    assert [(value["path"], value["value"]) for value in sorted_inherited(record)] == [
        ("/parameters/0/in", "query"),
        ("/parameters/0/name", "verbose"),
    ]


REFERENCED_URI = "override-ref.json"
REFERENCED_PATH_ITEM = REFERENCED_URI + "#/paths/~1pets"
REFERENCED_DOCUMENT = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {
        "/pets": {
            "parameters": [{"$ref": "#/components/parameters/Verbose"}],
            "get": {"responses": {"200": {"description": "Pets"}}},
            "post": {
                "parameters": [{"name": "verbose", "in": "query", "schema": {"type": "integer"}}],
                "responses": {"201": {"description": "Created"}},
            },
            "delete": {
                "parameters": [{"$ref": "#/components/parameters/Verbose"}],
                "responses": {"204": {"description": "Deleted"}},
            },
        }
    },
    "components": {"parameters": {"Verbose": {"name": "verbose", "in": "query", "schema": {"type": "boolean"}}}},
}


def test_operation_inherits_a_path_level_parameter_reference_as_one_r_leaf():
    record = records_by_id(build(REFERENCED_DOCUMENT, REFERENCED_URI))[REFERENCED_PATH_ITEM + "/get"]
    assert record["inherited"] == [
        {
            "source": REFERENCED_PATH_ITEM,
            "path": "/parameters/0/$ref",
            "leaf_class": "R",
            "value": "#/components/parameters/Verbose",
        }
    ]


@pytest.mark.parametrize(
    "method",
    [
        pytest.param("post", id="inline-operation-parameter"),
        pytest.param("delete", id="referenced-operation-parameter"),
    ],
)
def test_override_match_follows_local_references_on_both_sides(method):
    record = records_by_id(build(REFERENCED_DOCUMENT, REFERENCED_URI))[REFERENCED_PATH_ITEM + "/" + method]
    assert record["inherited"] == []


class _NameIsFilterable(OpenApiAdapter):
    """The adapter serving one more filterable key through the property the family declares it by."""

    @property
    def filterable_keys(self):
        return super().filterable_keys | {"name"}


class _NameIsEmbeddable(OpenApiAdapter):
    """The adapter serving one more embeddable key through the property the family declares it by."""

    @property
    def embeddable_keys(self):
        return super().embeddable_keys | {"name"}


def test_extending_the_filterable_keys_moves_a_leaf_into_filterable_values(golden_document):
    graph = _NameIsFilterable().build(golden_document("petstore-3.0.json"), U3, SHA)
    record = records_by_id(graph)[PET_ID_3]
    assert record["filterable"] == {
        "/parameters/0/name": "petId",
        "/parameters/0/in": "path",
        "/parameters/0/required": True,
        "/parameters/0/schema/type": "string",
    }


def test_extending_the_embeddable_keys_moves_a_leaf_into_text_values(golden_document):
    graph = _NameIsEmbeddable().build(golden_document("petstore-3.0.json"), U3, SHA)
    record = records_by_id(graph)[PET_ID_3]
    assert record["text"] == {"/parameters/0/name": "petId"}


@pytest.mark.parametrize(
    ("document", "uri", "operation"),
    [
        pytest.param("petstore-3.0.json", U3, U3 + "#/paths/~1pets/get", id="3.0-without-security"),
        pytest.param("petstore-2.0.json", U2, U2 + "#/paths/~1pets/get", id="2.0-without-security"),
    ],
)
def test_operation_without_security_holds_no_security_leaf(document, uri, operation, golden_document):
    record = records_by_id(build(golden_document(document), uri))[operation]
    held = {**record["filterable"], **record["text"], **record["other"]}
    assert "/security" not in held
