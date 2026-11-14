"""Shared by the text builder tests (.spec/p1-retrieval-build.md, Behaviour 4, 5 and 8).

The text builders read a unit graph that the real OpenAPI adapter builds from a hand-written document; no
application module is replaced. Each document is built afresh for every test that takes its graph. A unit
id is the document's URI, "#", and the RFC 6901 JSON Pointer of the unit in the original document; the
spec card's id is the URI and "#" alone.

- alerts.json, OpenAPI 3.0. Two path items whose escaped keys share leading characters, /alerts and
  /alerts/{id} (/paths/~1alerts and /paths/~1alerts~1{id}). A path whose key holds a tilde, slashes and
  braces, /~user/files/{path}. Path-level parameters given by $ref and inline; PATCH /alerts/{id} inherits
  both and adds one of each of its own, carries a request body, false, zero, null and an empty array;
  GET /alerts/{id} redeclares the path-level id parameter, so it inherits only the $ref one. GET /alerts
  has two responses whose codes share leading characters, 200 and 206. /alerts carries a summary, a parent
  title (orchestrator ruling R24b); /alerts/{id} carries only a description, which is not a title. Three
  component schemas (ruling R24a): Alert with a title, a description and properties, one of them with
  properties of its own; Level with a title and an example but no properties; Page with properties but no
  title or description. Plus the parameters Tenant and Verbose and the response NotFound, which never become
  segments (R22b). info extension keys hold a literal "~1", a backslash, an apostrophe, a double quote and
  non-ASCII text.
- untitled.json, OpenAPI 3.0 without info.title, so its document title is its URI (orchestrator ruling
  R17e: the spec card's display name is info.title, else the URI).
- petstore-2.0.json, Swagger 2.0: one operation with a $ref parameter, one definition, one shared
  parameter.

`leaf_segment` builds the leaf partition's segment for one leaf: exactly one unit, the one holding the leaf,
and the leaf's pointer relative to that unit's root, as the Segment contract states. A unit segment has no
leaf.
"""

import copy

import pytest

from jsonrag.contracts import Segment
from jsonrag.openapi import OpenApiAdapter

SHA256 = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

ALERTS_URI = "alerts.json"
ALERTS = {
    "components": {
        "parameters": {
            "Tenant": {
                "description": "The tenant the caller acts for",
                "in": "header",
                "name": "X-Tenant",
                "schema": {"type": "string"},
            },
            "Verbose": {"in": "query", "name": "verbose", "schema": {"type": "boolean"}},
        },
        "responses": {"NotFound": {"description": "No alert has that number"}},
        "schemas": {
            "Alert": {
                "description": "An alert raised by a monitor.",
                "properties": {
                    "id": {"type": "string"},
                    "level": {"enum": ["info", "critical"], "type": "string"},
                    "source": {"properties": {"host": {"type": "string"}}, "type": "object"},
                },
                "title": "Monitor alert",
                "type": "object",
            },
            "Level": {"enum": ["info", "critical"], "example": "critical", "title": "Alert level", "type": "string"},
            "Page": {"properties": {"cursor": {"type": "string"}}, "type": "object"},
        },
    },
    "info": {
        "title": "Alert service",
        "version": "1.0.0",
        "x-a~1b": "tilde one",
        "x-back\\slash": "backslash",
        "x-café-東京": "Zeige ein Café, ü ö ß",
        "x-o'brien": "apostrophe",
        'x-say "hi"': "double quote",
    },
    "openapi": "3.0.3",
    "paths": {
        "/alerts": {
            "get": {
                "operationId": "listAlerts",
                "parameters": [{"in": "query", "name": "since", "schema": {"type": "string"}}],
                "responses": {
                    "200": {"description": "The alerts"},
                    "206": {"description": "Part of the alerts"},
                },
                "summary": "List alerts",
            },
            "parameters": [{"$ref": "#/components/parameters/Tenant"}],
            "summary": "Alert collection",
            "post": {
                "operationId": "raiseAlert",
                "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Alert"}}}},
                "responses": {"201": {"description": "Raised"}},
                "summary": "Raise an alert",
            },
        },
        "/alerts/{id}": {
            "description": "One alert, by its number",
            "get": {
                "description": "Shows one alert with its level.",
                "operationId": "showAlert",
                "parameters": [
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
            "parameters": [
                {"$ref": "#/components/parameters/Tenant"},
                {
                    "description": "The alert number",
                    "in": "path",
                    "name": "id",
                    "required": True,
                    "schema": {"type": "string"},
                },
            ],
            "patch": {
                "deprecated": False,
                "description": "Changes the level of one alert.",
                "operationId": "updateAlert",
                "parameters": [
                    {"$ref": "#/components/parameters/Verbose"},
                    {"in": "query", "name": "notify", "schema": {"type": "boolean"}},
                ],
                "requestBody": {
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Alert"}}},
                    "description": "The alert with its new level",
                    "required": True,
                },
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
        },
        "/~user/files/{path}": {
            "put": {
                "operationId": "storeFile",
                "responses": {"204": {"description": "Stored"}},
                "summary": "Store one file",
            },
        },
    },
}

UNTITLED_URI = "untitled.json"
UNTITLED = {
    "info": {"version": "1.0.0"},
    "openapi": "3.0.3",
    "paths": {
        "/alerts": {
            "get": {
                "operationId": "listAlerts",
                "responses": {"200": {"description": "The alerts"}},
                "summary": "List alerts",
            },
        },
    },
}

PETSTORE_2_URI = "petstore-2.0.json"
PETSTORE_2 = {
    "definitions": {
        "Pet": {
            "description": "A pet in the store.",
            "properties": {"name": {"type": "string"}},
            "type": "object",
        },
    },
    "info": {"title": "Petstore", "version": "1.0.0"},
    "parameters": {"Limit": {"in": "query", "name": "limit", "type": "integer"}},
    "paths": {
        "/pets": {
            "get": {
                "description": "Lists every pet in the store.",
                "operationId": "listPets",
                "parameters": [{"$ref": "#/parameters/Limit"}],
                "responses": {
                    "200": {
                        "description": "The pets",
                        "schema": {"items": {"$ref": "#/definitions/Pet"}, "type": "array"},
                    },
                },
                "summary": "List pets",
            },
        },
    },
    "swagger": "2.0",
}


def build_graph(document, uri):
    """The unit graph the real OpenAPI adapter builds from a copy of the document, named by uri."""
    return OpenApiAdapter().build(copy.deepcopy(document), uri, SHA256)


def leaf_segment(unit_id, leaf):
    """The leaf partition's segment for one leaf: the one unit holding it, and the leaf's JSON Pointer
    relative to that unit's root (the Segment contract)."""
    return Segment(units=(unit_id,), leaf=leaf)


@pytest.fixture
def alerts_graph():
    """The unit graph of alerts.json."""
    return build_graph(ALERTS, ALERTS_URI)


@pytest.fixture
def alerts_document():
    """The parsed alerts.json, a fresh copy, for the baseline chunkers."""
    return copy.deepcopy(ALERTS)


@pytest.fixture
def untitled_graph():
    """The unit graph of untitled.json, a document without info.title."""
    return build_graph(UNTITLED, UNTITLED_URI)


@pytest.fixture
def swagger_graph():
    """The unit graph of petstore-2.0.json, a Swagger 2.0 document."""
    return build_graph(PETSTORE_2, PETSTORE_2_URI)


@pytest.fixture(name="build_graph")
def build_graph_fixture():
    """build_graph, for tests that build a document of their own."""
    return build_graph


@pytest.fixture(name="leaf_segment")
def leaf_segment_fixture():
    """leaf_segment, for tests: the leaf partition's segment for one leaf, given its unit and its pointer
    relative to that unit's root."""
    return leaf_segment
