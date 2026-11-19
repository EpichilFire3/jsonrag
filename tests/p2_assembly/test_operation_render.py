"""The P2-assembly render of one whole operation, in each of the six serialisations (.spec/p2-assembly-card.md,
Behaviour 1 and 5, technical constraint on pointers + minified; ticket #56 criteria 1 to 4).

A render is the operation's method and path on a first line (the operation unit's display name), then the
operation object with its path-level parameters copied in and every x- key and example kept, and no separate
breadcrumb line. References stay as pointers, which is the pointers reference policy. Each render reports
whether it passes round-trip.

The hand document below is built through the real OpenAPI adapter, the way tests/partitions builds its own.
/kennels/{kennelId}/dogs declares two path-level parameters and a summary; its get inherits both and declares
one of its own with an example, carries an x- key, a media-type examples map and a $ref to Dog; its post
redeclares kennelId (same name and in), so it inherits only X-Registry-Region. /flags head holds values that
are present though null, false, zero, empty or an empty container, under a path item without parameters.

Where the copied-in parameters sit follows P1's copy, inherited ahead of the operation's own (ledger ruling),
because the pointers + minified render must equal P1's hit text for the same operation plus method and path.
"""

import copy
import json

import pytest

from jsonrag.openapi import OpenApiAdapter
from p1_retrieval.partitions import OperationPartition, project_hits
from p2_assembly.operation import render_operation

SHA = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
NAME = "kennels.json"
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
LOSSLESS = ["pretty", "minified", "unquoted"]
JSON_SERIALISATIONS = ["pretty", "minified"]

LIST_DOGS = "kennels.json#/paths/~1kennels~1{kennelId}~1dogs/get"
REGISTER_DOG = "kennels.json#/paths/~1kennels~1{kennelId}~1dogs/post"
CHECK_FLAGS = "kennels.json#/paths/~1flags/head"

KENNEL_ID = {
    "description": "The kennel holding the dogs",
    "in": "path",
    "name": "kennelId",
    "required": True,
    "schema": {"type": "string"},
}
REGION = {
    "description": "The registry region",
    "in": "header",
    "name": "X-Registry-Region",
    "schema": {"type": "string"},
}
BREED = {
    "description": "Only dogs of this breed",
    "example": "whippet-longcoat",
    "in": "query",
    "name": "breed",
    "schema": {"type": "string"},
}
KENNEL_ID_REDECLARED = {
    "description": "The kennel taking the dog",
    "in": "path",
    "name": "kennelId",
    "required": True,
    "schema": {"type": "string"},
}
LIST_DOGS_RESPONSES = {
    "200": {
        "content": {
            "application/json": {
                "examples": {"one-dog": {"value": [{"name": "Biscuit the beagle"}]}},
                "schema": {"items": {"$ref": "#/components/schemas/Dog"}, "type": "array"},
            },
        },
        "description": "The dogs",
    },
}
REGISTER_DOG_BODY = {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Dog"}}}}
FLAGS_OPERATION = {
    "deprecated": False,
    "operationId": "checkFlags",
    "responses": {"204": {"description": "No content", "headers": {}}},
    "security": [{}],
    "tags": [],
    "x-note": "",
    "x-owner": None,
    "x-retry-count": 0,
}

KENNELS = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Registry Service", "version": "2.1.0"},
    "paths": {
        "/kennels/{kennelId}/dogs": {
            "summary": "Dog roster",
            "parameters": [KENNEL_ID, REGION],
            "get": {
                "operationId": "listDogs",
                "parameters": [BREED],
                "responses": LIST_DOGS_RESPONSES,
                "x-rate-limit-tier": "gold-plan",
            },
            "post": {
                "operationId": "registerDog",
                "parameters": [KENNEL_ID_REDECLARED],
                "requestBody": REGISTER_DOG_BODY,
                "responses": {"201": {"description": "Registered"}},
            },
        },
        "/flags": {"head": FLAGS_OPERATION},
    },
    "components": {
        "schemas": {
            "Dog": {
                "properties": {
                    "microchipCode": {"description": "Fifteen-digit implant code", "type": "string"},
                    "name": {"type": "string"},
                },
                "required": ["name"],
                "type": "object",
            },
        },
    },
}

# The operation object each JSON render must parse back to, its first line cut off: path-level parameters
# copied in ahead of the operation's own, a redeclared one not inherited, nothing added where nothing is
# inherited.
WHOLE_LIST_DOGS = {
    "operationId": "listDogs",
    "parameters": [KENNEL_ID, REGION, BREED],
    "responses": LIST_DOGS_RESPONSES,
    "x-rate-limit-tier": "gold-plan",
}
WHOLE_REGISTER_DOG = {
    "operationId": "registerDog",
    "parameters": [REGION, KENNEL_ID_REDECLARED],
    "requestBody": REGISTER_DOG_BODY,
    "responses": {"201": {"description": "Registered"}},
}
WHOLE_CHECK_FLAGS = {
    "deprecated": False,
    "operationId": "checkFlags",
    "responses": {"204": {"description": "No content", "headers": {}}},
    "security": [{}],
    "tags": [],
    "x-note": "",
    "x-owner": None,
    "x-retry-count": 0,
}


@pytest.fixture(scope="module")
def kennels_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the kennels document."""
    return OpenApiAdapter().build(copy.deepcopy(KENNELS), NAME, SHA)


def test_render_operation_returns_one_render_per_serialisation(kennels_graph):
    renders = render_operation(kennels_graph, LIST_DOGS)
    assert sorted(renders) == SIX


@pytest.mark.parametrize("serialisation", SIX)
def test_render_text_keeps_the_x_key_and_its_value(serialisation, kennels_graph):
    text = render_operation(kennels_graph, LIST_DOGS)[serialisation].text
    assert ["x-rate-limit-tier" in text, "gold-plan" in text] == [True, True]


@pytest.mark.parametrize("serialisation", SIX)
def test_render_text_keeps_the_examples(serialisation, kennels_graph):
    text = render_operation(kennels_graph, LIST_DOGS)[serialisation].text
    assert ["whippet-longcoat" in text, "one-dog" in text, "Biscuit the beagle" in text] == [True, True, True]


@pytest.mark.parametrize(
    ("operation", "whole"),
    [
        pytest.param(LIST_DOGS, WHOLE_LIST_DOGS, id="list-dogs-inherits-both-path-parameters"),
        pytest.param(REGISTER_DOG, WHOLE_REGISTER_DOG, id="register-dog-redeclares-one-path-parameter"),
        pytest.param(CHECK_FLAGS, WHOLE_CHECK_FLAGS, id="check-flags-null-false-zero-and-empty-values"),
    ],
)
@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_json_render_is_the_whole_operation_object(serialisation, operation, whole, kennels_graph):
    text = render_operation(kennels_graph, operation)[serialisation].text
    assert json.loads(text.split("\n", 1)[1]) == whole


@pytest.mark.parametrize("serialisation", SIX)
def test_render_text_holds_the_path_level_parameter_values(serialisation, kennels_graph):
    # Each value below lies only in the path item's parameters, never in the get's own subtree.
    text = render_operation(kennels_graph, LIST_DOGS)[serialisation].text
    assert ["The kennel holding the dogs" in text, "X-Registry-Region" in text, "The registry region" in text] == [
        True,
        True,
        True,
    ]


@pytest.mark.parametrize("serialisation", SIX)
def test_render_first_line_is_the_operation_method_and_path(serialisation, kennels_graph):
    text = render_operation(kennels_graph, LIST_DOGS)[serialisation].text
    assert text.split("\n")[0] == "GET /kennels/{kennelId}/dogs"


@pytest.mark.parametrize("serialisation", SIX)
def test_render_adds_no_breadcrumb_line(serialisation, kennels_graph):
    # A short breadcrumb repeats the method and path on a line of its own; a long one names the document
    # title, the path item's summary and the unit's pointer. None of the three lies in the operation object.
    text = render_operation(kennels_graph, LIST_DOGS)[serialisation].text
    assert (
        text.split("\n").count("GET /kennels/{kennelId}/dogs"),
        "Kennel Registry Service" in text,
        "Dog roster" in text,
        "/paths/~1kennels~1{kennelId}~1dogs/get" in text,
    ) == (1, False, False, False)


@pytest.mark.parametrize("serialisation", SIX)
def test_render_holds_the_reference_as_a_pointer(serialisation, kennels_graph):
    text = render_operation(kennels_graph, LIST_DOGS)[serialisation].text
    assert "#/components/schemas/Dog" in text


@pytest.mark.parametrize("serialisation", SIX)
def test_render_leaves_the_referenced_schema_out(serialisation, kennels_graph):
    # Dog's own members appear nowhere in the operation: they would only arrive by expanding the $ref.
    text = render_operation(kennels_graph, LIST_DOGS)[serialisation].text
    assert ["microchipCode" in text, "Fifteen-digit implant code" in text] == [False, False]


@pytest.mark.parametrize(
    "operation",
    [
        pytest.param(LIST_DOGS, id="list-dogs"),
        pytest.param(REGISTER_DOG, id="register-dog"),
        pytest.param(CHECK_FLAGS, id="check-flags"),
    ],
)
@pytest.mark.parametrize("serialisation", LOSSLESS)
def test_lossless_render_passes_round_trip(serialisation, operation, kennels_graph):
    assert render_operation(kennels_graph, operation)[serialisation].is_round_trip is True


@pytest.mark.parametrize(
    ("operation", "method_and_path"),
    [
        pytest.param(LIST_DOGS, "GET /kennels/{kennelId}/dogs", id="list-dogs"),
        pytest.param(REGISTER_DOG, "POST /kennels/{kennelId}/dogs", id="register-dog"),
        pytest.param(CHECK_FLAGS, "HEAD /flags", id="check-flags"),
    ],
)
def test_pointers_minified_render_is_the_p1_hit_text_under_the_method_and_path(
    operation, method_and_path, kennels_graph
):
    segments = OperationPartition().partition(kennels_graph)
    hits = dict(zip([tuple(segment.units) for segment in segments], project_hits(kennels_graph, segments), strict=True))
    text = render_operation(kennels_graph, operation)["minified"].text
    assert text == f"{method_and_path}\n{hits[(operation,)].text}"
