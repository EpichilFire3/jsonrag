"""The four text builders for segments of the operation and operation+component partitions, terse,
descriptive, full and multi-view, as the P1 card's section 2.1 defines each level
(.spec/p1-retrieval-build.md, Behaviour 4; ticket criteria 1 to 4).

The card's E row: "terse: method + path + summary; descriptive: service title + method + path + summary +
description + parameter names; full: whole operation minus examples and requestBody; multi-view: max score
over terse, descriptive and full."

- terse holds the operation's method, path and summary only: "<METHOD> <path>", then the summary.
- descriptive holds the service title, "<METHOD> <path>", the summary, the description and the names of
  the parameters that apply, the path-level ones the operation inherits ahead of its own. The service title
  is the spec card's display name, info.title (orchestrator ruling R17e). A $ref parameter is named by the
  parameter it references, by that parameter's name.
- full holds "<METHOD> <path>", then the whole operation as JSON minus its examples and its requestBody,
  with the path-level parameters it inherits copied in ahead of its own and every $ref kept as written. An
  example is any "example" or "examples" member; a schema property of either name is not an example, nor
  is an x-example, x-examples or x-ms-examples extension, and a Swagger 2.0 body or formData parameter is
  not a requestBody (orchestrator ruling R24c).
- multi-view yields the terse, descriptive and full texts of the segment, in that order, for the ranking to
  take the maximum score over.

Every text here is under breadcrumb none, so each is the builder's own output (criterion 6). The layout,
one part per line and "parameters: " ahead of the comma-separated names, is the format the implementation's
printed examples show (the ledger's surface facts); the content comes from the criteria. A full text is
compared as its first line and the JSON object after it, so key order and spacing, which the spec does not
state, decide nothing.

The card says nothing about a component segment's text; orchestrator ruling R24a settles it. Only component
schemas become segments (R22b). A schema reads each level the way an operation does: its display name
("schema:<name>", R17e) stands for method and path, its JSON Schema title for the summary, its description
for the description, and its own property names, written "properties: a, b" with no nested ones, for the
parameter names. terse is the display name and the title; descriptive is the service title, the display
name, the title, the description and the property names; full is the display name and the whole schema
minus examples; multi-view yields the three. A part the schema lacks is left out.
"""

import json

import pytest

from jsonrag.contracts import Segment
from p1_retrieval.texts import UnitText

TERSE = "terse"
DESCRIPTIVE = "descriptive"
FULL = "full"
MULTI_VIEW = "multi-view"
NONE = "none"

LIST_ALERTS = Segment(units=("alerts.json#/paths/~1alerts/get",), leaf=None)
SHOW_ALERT = Segment(units=("alerts.json#/paths/~1alerts~1{id}/get",), leaf=None)
UPDATE_ALERT = Segment(units=("alerts.json#/paths/~1alerts~1{id}/patch",), leaf=None)
STORE_FILE = Segment(units=("alerts.json#/paths/~1~0user~1files~1{path}/put",), leaf=None)
LIST_PETS = Segment(units=("petstore-2.0.json#/paths/~1pets/get",), leaf=None)

ALERT_SCHEMA = Segment(units=("alerts.json#/components/schemas/Alert",), leaf=None)
LEVEL_SCHEMA = Segment(units=("alerts.json#/components/schemas/Level",), leaf=None)
PAGE_SCHEMA = Segment(units=("alerts.json#/components/schemas/Page",), leaf=None)

ALERT_SCHEMA_TERSE = "schema:Alert\nMonitor alert"
ALERT_SCHEMA_DESCRIPTIVE = (
    "Alert service\nschema:Alert\nMonitor alert\nAn alert raised by a monitor.\nproperties: id, level, source"
)
ALERT_SCHEMA_FULL = (
    "schema:Alert",
    {
        "description": "An alert raised by a monitor.",
        "properties": {
            "id": {"type": "string"},
            "level": {"enum": ["info", "critical"], "type": "string"},
            "source": {"properties": {"host": {"type": "string"}}, "type": "object"},
        },
        "title": "Monitor alert",
        "type": "object",
    },
)

UPDATE_ALERT_TERSE = "PATCH /alerts/{id}\nUpdate one alert"
UPDATE_ALERT_DESCRIPTIVE = (
    "Alert service\n"
    "PATCH /alerts/{id}\n"
    "Update one alert\n"
    "Changes the level of one alert.\n"
    "parameters: X-Tenant, id, verbose, notify"
)
UPDATE_ALERT_FULL = (
    "PATCH /alerts/{id}",
    {
        "deprecated": False,
        "description": "Changes the level of one alert.",
        "operationId": "updateAlert",
        "parameters": [
            {"$ref": "#/components/parameters/Tenant"},
            {
                "description": "The alert number",
                "in": "path",
                "name": "id",
                "required": True,
                "schema": {"type": "string"},
            },
            {"$ref": "#/components/parameters/Verbose"},
            {"in": "query", "name": "notify", "schema": {"type": "boolean"}},
        ],
        "responses": {
            "200": {
                "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Alert"}}},
                "description": "The changed alert",
            },
            "404": {"$ref": "#/components/responses/NotFound"},
        },
        "security": [],
        "summary": "Update one alert",
        "tags": ["alerts"],
        "x-note": None,
        "x-rate-limit": 0,
    },
)
SHOW_ALERT_FULL = (
    "GET /alerts/{id}",
    {
        "description": "Shows one alert with its level.",
        "operationId": "showAlert",
        "parameters": [
            {"$ref": "#/components/parameters/Tenant"},
            {
                "description": "The alert number, redeclared",
                "in": "path",
                "name": "id",
                "required": True,
                "schema": {"type": "string"},
            },
        ],
        "responses": {"200": {"description": "The alert"}},
        "summary": "Show one alert",
    },
)


def read_full(text):
    """A full text as its first line and the JSON object after it."""
    heading, _, body = text.partition("\n")
    return heading, json.loads(body)


@pytest.mark.parametrize(
    ("graph", "segment", "terse"),
    [
        pytest.param("alerts_graph", UPDATE_ALERT, UPDATE_ALERT_TERSE, id="operation-with-description-and-parameters"),
        pytest.param("alerts_graph", LIST_ALERTS, "GET /alerts\nList alerts", id="operation-of-a-path-another-extends"),
        pytest.param(
            "alerts_graph",
            STORE_FILE,
            "PUT /~user/files/{path}\nStore one file",
            id="path-with-tilde-slashes-and-braces",
        ),
        pytest.param("swagger_graph", LIST_PETS, "GET /pets\nList pets", id="swagger-2-operation"),
    ],
)
def test_terse_text_holds_method_path_and_summary_only(graph, segment, terse, request):
    texts = UnitText(TERSE, NONE).build(segment, request.getfixturevalue(graph))
    assert texts == (terse,)


@pytest.mark.parametrize(
    ("graph", "segment", "descriptive"),
    [
        pytest.param(
            "alerts_graph",
            UPDATE_ALERT,
            UPDATE_ALERT_DESCRIPTIVE,
            id="path-level-reference-and-inline-ahead-of-own-reference-and-inline",
        ),
        pytest.param(
            "alerts_graph",
            SHOW_ALERT,
            "Alert service\n"
            "GET /alerts/{id}\n"
            "Show one alert\n"
            "Shows one alert with its level.\n"
            "parameters: X-Tenant, id",
            id="own-parameter-overrides-the-path-level-one",
        ),
        pytest.param(
            "swagger_graph",
            LIST_PETS,
            "Petstore\nGET /pets\nList pets\nLists every pet in the store.\nparameters: limit",
            id="swagger-2-reference-parameter",
        ),
    ],
)
def test_descriptive_text_holds_title_method_path_summary_description_and_parameter_names(
    graph, segment, descriptive, request
):
    texts = UnitText(DESCRIPTIVE, NONE).build(segment, request.getfixturevalue(graph))
    assert texts == (descriptive,)


@pytest.mark.parametrize(
    ("segment", "full"),
    [
        pytest.param(UPDATE_ALERT, UPDATE_ALERT_FULL, id="path-level-parameters-copied-in-ahead-of-own"),
        pytest.param(SHOW_ALERT, SHOW_ALERT_FULL, id="overridden-path-level-parameter-left-out"),
    ],
)
def test_full_text_is_the_heading_and_the_whole_operation(segment, full, alerts_graph):
    texts = UnitText(FULL, NONE).build(segment, alerts_graph)
    assert tuple(map(read_full, texts)) == (full,)


# One-operation documents for the parts the full level leaves out. Each holds a requestBodies component, so
# a request body can be given by reference.

REQUEST_BODY_COMPONENTS = {
    "requestBodies": {
        "AlertBody": {"content": {"application/json": {"schema": {"type": "object"}}}, "required": True},
    },
}


def one_operation_document(method, operation):
    """An OpenAPI 3.0 document whose one path item, /alerts, holds the operation under method."""
    return {
        "components": REQUEST_BODY_COMPONENTS,
        "info": {"title": "Alert service", "version": "1.0.0"},
        "openapi": "3.0.3",
        "paths": {"/alerts": {method: operation}},
    }


RAISE_ALERT_WITHOUT_BODY = {
    "operationId": "raiseAlert",
    "responses": {"201": {"description": "Raised"}},
    "summary": "Raise an alert",
}


@pytest.mark.parametrize(
    "request_body",
    [
        pytest.param(
            {
                "content": {"application/json": {"schema": {"type": "object"}}},
                "description": "The alert to raise",
                "required": True,
            },
            id="inline",
        ),
        pytest.param({"$ref": "#/components/requestBodies/AlertBody"}, id="by-reference"),
    ],
)
def test_full_text_leaves_out_the_request_body(request_body, build_graph):
    graph = build_graph(
        one_operation_document("post", {**RAISE_ALERT_WITHOUT_BODY, "requestBody": request_body}),
        "raise.json",
    )
    texts = UnitText(FULL, NONE).build(Segment(units=("raise.json#/paths/~1alerts/post",), leaf=None), graph)
    assert tuple(map(read_full, texts)) == (("POST /alerts", RAISE_ALERT_WITHOUT_BODY),)


LIST_ALERTS_BY_LEVEL = {
    "operationId": "listAlerts",
    "parameters": [{"in": "query", "name": "level", "schema": {"type": "string"}}],
    "responses": {"200": {"description": "The alerts"}},
    "summary": "List alerts",
}

LIST_ALERTS_AS_JSON = {
    "operationId": "listAlerts",
    "responses": {
        "200": {"content": {"application/json": {"schema": {"type": "object"}}}, "description": "The alerts"},
    },
    "summary": "List alerts",
}

LIST_ALERTS_WITH_LEVELS = {
    "operationId": "listAlerts",
    "responses": {
        "200": {
            "content": {
                "application/json": {"schema": {"properties": {"level": {"type": "string"}}, "type": "object"}},
            },
            "description": "The alerts",
        },
    },
    "summary": "List alerts",
}


@pytest.mark.parametrize(
    ("operation", "without_examples"),
    [
        pytest.param(
            {
                "operationId": "listAlerts",
                "parameters": [{"example": "critical", "in": "query", "name": "level", "schema": {"type": "string"}}],
                "responses": {"200": {"description": "The alerts"}},
                "summary": "List alerts",
            },
            LIST_ALERTS_BY_LEVEL,
            id="parameter-example",
        ),
        pytest.param(
            {
                "operationId": "listAlerts",
                "parameters": [
                    {
                        "examples": {"critical": {"summary": "Critical only", "value": "critical"}},
                        "in": "query",
                        "name": "level",
                        "schema": {"type": "string"},
                    },
                ],
                "responses": {"200": {"description": "The alerts"}},
                "summary": "List alerts",
            },
            LIST_ALERTS_BY_LEVEL,
            id="parameter-examples",
        ),
        pytest.param(
            {
                "operationId": "listAlerts",
                "parameters": [{"in": "query", "name": "level", "schema": {"example": "critical", "type": "string"}}],
                "responses": {"200": {"description": "The alerts"}},
                "summary": "List alerts",
            },
            LIST_ALERTS_BY_LEVEL,
            id="parameter-schema-example",
        ),
        pytest.param(
            {
                "operationId": "listAlerts",
                "responses": {
                    "200": {
                        "content": {
                            "application/json": {"example": {"level": "critical"}, "schema": {"type": "object"}},
                        },
                        "description": "The alerts",
                    },
                },
                "summary": "List alerts",
            },
            LIST_ALERTS_AS_JSON,
            id="media-type-example",
        ),
        pytest.param(
            {
                "operationId": "listAlerts",
                "responses": {
                    "200": {
                        "content": {
                            "application/json": {
                                "examples": {
                                    "one": {"summary": "One critical alert", "value": {"level": "critical"}},
                                },
                                "schema": {"type": "object"},
                            },
                        },
                        "description": "The alerts",
                    },
                },
                "summary": "List alerts",
            },
            LIST_ALERTS_AS_JSON,
            id="media-type-examples",
        ),
        pytest.param(
            {
                "operationId": "listAlerts",
                "responses": {
                    "200": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "properties": {"level": {"example": "critical", "type": "string"}},
                                    "type": "object",
                                },
                            },
                        },
                        "description": "The alerts",
                    },
                },
                "summary": "List alerts",
            },
            LIST_ALERTS_WITH_LEVELS,
            id="response-schema-property-example",
        ),
    ],
)
def test_full_text_leaves_out_every_example(operation, without_examples, build_graph):
    graph = build_graph(one_operation_document("get", operation), "examples.json")
    texts = UnitText(FULL, NONE).build(Segment(units=("examples.json#/paths/~1alerts/get",), leaf=None), graph)
    assert tuple(map(read_full, texts)) == (("GET /alerts", without_examples),)


# A member of "properties" is a schema property, not an example, whatever its name; the card drops examples,
# so properties named "example" and "examples" stay, while the example inside the first one goes.


def test_full_text_keeps_schema_properties_named_example_and_examples(build_graph):
    operation = {
        "operationId": "listAlerts",
        "responses": {
            "200": {
                "content": {
                    "application/json": {
                        "schema": {
                            "properties": {
                                "example": {"example": "first", "type": "string"},
                                "examples": {"items": {"type": "string"}, "type": "array"},
                            },
                            "type": "object",
                        },
                    },
                },
                "description": "The alerts",
            },
        },
        "summary": "List alerts",
    }
    graph = build_graph(one_operation_document("get", operation), "properties.json")
    texts = UnitText(FULL, NONE).build(Segment(units=("properties.json#/paths/~1alerts/get",), leaf=None), graph)
    assert tuple(map(read_full, texts)) == (
        (
            "GET /alerts",
            {
                "operationId": "listAlerts",
                "responses": {
                    "200": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "properties": {
                                        "example": {"type": "string"},
                                        "examples": {"items": {"type": "string"}, "type": "array"},
                                    },
                                    "type": "object",
                                },
                            },
                        },
                        "description": "The alerts",
                    },
                },
                "summary": "List alerts",
            },
        ),
    )


# Orchestrator ruling R24c reads "minus examples and requestBody" literally: a Swagger 2.0 body or formData
# parameter is not a requestBody, and an x-example, x-examples or x-ms-examples extension is not an example.


@pytest.mark.parametrize(
    "parameter",
    [
        pytest.param({"in": "body", "name": "pet", "schema": {"type": "object"}}, id="body"),
        pytest.param({"in": "formData", "name": "tag", "type": "string"}, id="form-data"),
    ],
)
def test_full_text_keeps_a_swagger_2_body_or_form_data_parameter(parameter, build_graph):
    operation = {
        "operationId": "createPet",
        "parameters": [parameter],
        "responses": {"201": {"description": "Created"}},
        "summary": "Create a pet",
    }
    document = {
        "info": {"title": "Petstore", "version": "1.0.0"},
        "paths": {"/pets": {"post": operation}},
        "swagger": "2.0",
    }
    graph = build_graph(document, "create-pet-2.0.json")
    texts = UnitText(FULL, NONE).build(Segment(units=("create-pet-2.0.json#/paths/~1pets/post",), leaf=None), graph)
    assert tuple(map(read_full, texts)) == (
        (
            "POST /pets",
            {
                "operationId": "createPet",
                "parameters": [parameter],
                "responses": {"201": {"description": "Created"}},
                "summary": "Create a pet",
            },
        ),
    )


def test_full_text_keeps_example_extensions(build_graph):
    operation = {
        "operationId": "listAlerts",
        "parameters": [{"in": "query", "name": "level", "schema": {"type": "string"}, "x-example": "critical"}],
        "responses": {"200": {"description": "The alerts", "x-examples": {"one": "a single alert"}}},
        "summary": "List alerts",
        "x-ms-examples": {"List": "examples/list.json"},
    }
    graph = build_graph(one_operation_document("get", operation), "extensions.json")
    texts = UnitText(FULL, NONE).build(Segment(units=("extensions.json#/paths/~1alerts/get",), leaf=None), graph)
    assert tuple(map(read_full, texts)) == (
        (
            "GET /alerts",
            {
                "operationId": "listAlerts",
                "parameters": [{"in": "query", "name": "level", "schema": {"type": "string"}, "x-example": "critical"}],
                "responses": {"200": {"description": "The alerts", "x-examples": {"one": "a single alert"}}},
                "summary": "List alerts",
                "x-ms-examples": {"List": "examples/list.json"},
            },
        ),
    )


def test_multi_view_yields_the_terse_descriptive_and_full_texts_in_that_order(alerts_graph):
    texts = UnitText(MULTI_VIEW, NONE).build(UPDATE_ALERT, alerts_graph)
    assert (*texts[:2], *map(read_full, texts[2:])) == (
        UPDATE_ALERT_TERSE,
        UPDATE_ALERT_DESCRIPTIVE,
        UPDATE_ALERT_FULL,
    )


@pytest.mark.parametrize(
    ("segment", "terse"),
    [
        pytest.param(ALERT_SCHEMA, ALERT_SCHEMA_TERSE, id="title-description-and-properties"),
        pytest.param(LEVEL_SCHEMA, "schema:Level\nAlert level", id="title-without-properties"),
        pytest.param(PAGE_SCHEMA, "schema:Page", id="no-title-left-out"),
    ],
)
def test_component_schema_terse_text_is_its_display_name_and_title(segment, terse, alerts_graph):
    texts = UnitText(TERSE, NONE).build(segment, alerts_graph)
    assert texts == (terse,)


@pytest.mark.parametrize(
    ("segment", "descriptive"),
    [
        pytest.param(ALERT_SCHEMA, ALERT_SCHEMA_DESCRIPTIVE, id="own-property-names-not-nested-ones"),
        pytest.param(
            LEVEL_SCHEMA,
            "Alert service\nschema:Level\nAlert level",
            id="no-description-and-no-properties-left-out",
        ),
        pytest.param(
            PAGE_SCHEMA,
            "Alert service\nschema:Page\nproperties: cursor",
            id="no-title-and-no-description-left-out",
        ),
    ],
)
def test_component_schema_descriptive_text_holds_title_description_and_property_names(
    segment, descriptive, alerts_graph
):
    texts = UnitText(DESCRIPTIVE, NONE).build(segment, alerts_graph)
    assert texts == (descriptive,)


@pytest.mark.parametrize(
    ("segment", "full"),
    [
        pytest.param(ALERT_SCHEMA, ALERT_SCHEMA_FULL, id="whole-schema"),
        pytest.param(
            LEVEL_SCHEMA,
            ("schema:Level", {"enum": ["info", "critical"], "title": "Alert level", "type": "string"}),
            id="example-left-out",
        ),
        pytest.param(
            PAGE_SCHEMA,
            ("schema:Page", {"properties": {"cursor": {"type": "string"}}, "type": "object"}),
            id="untitled-schema",
        ),
    ],
)
def test_component_schema_full_text_is_its_display_name_and_the_whole_schema_minus_examples(
    segment, full, alerts_graph
):
    texts = UnitText(FULL, NONE).build(segment, alerts_graph)
    assert tuple(map(read_full, texts)) == (full,)


def test_component_schema_multi_view_yields_its_terse_descriptive_and_full_texts(alerts_graph):
    texts = UnitText(MULTI_VIEW, NONE).build(ALERT_SCHEMA, alerts_graph)
    assert (*texts[:2], *map(read_full, texts[2:])) == (
        ALERT_SCHEMA_TERSE,
        ALERT_SCHEMA_DESCRIPTIVE,
        ALERT_SCHEMA_FULL,
    )
