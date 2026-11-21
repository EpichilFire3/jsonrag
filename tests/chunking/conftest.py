"""Shared by the baseline chunker tests (.spec/p1-retrieval-build.md, Behaviour 3 and 8).

window-512 and recursive-json cut chunks from a document's raw text and emit hits directly, each hit
covering the minimal set of RFC 6901 JSON Pointers its chunk covers. The two checks both chunkers' tests
make, which covered pointers name nothing in the original document and which operations no hit covers,
are tests/conftest.py's unresolved_pointers and uncovered_operations fixtures, written from RFC 6901 and
requirement 20 rather than taken from the product or evaluation package.

The edge documents are small hand-written API descriptions, each with the operations it holds. Their keys
are sorted at every level, so the minified text lists the leaves in one order whether or not the minifier
sorts keys. They carry the inputs the edge-case checklist names for a document: keys with ~, / and braces,
non-ASCII and control characters, empty containers, null, false and an empty key, and a Swagger 2.0 root.
"""

from types import SimpleNamespace

import pytest

TILDE_SLASH_AND_BRACES = SimpleNamespace(
    name="alerts.json",
    document={
        "components": {
            "schemas": {
                "Alert": {
                    "properties": {
                        "id": {"type": "string"},
                        "level": {"enum": ["info", "warn"], "type": "string"},
                    },
                    "type": "object",
                },
            },
        },
        "info": {"title": "Alert service", "version": "1.0.0", "x-a~b/c": "tilde and slash"},
        "openapi": "3.0.3",
        "paths": {
            "/alerts": {
                "get": {
                    "operationId": "listAlerts",
                    "responses": {"200": {"description": "The alerts"}},
                    "summary": "List alerts",
                },
                "parameters": [{"in": "header", "name": "X-Tenant"}, {"in": "query", "name": "since"}],
                "post": {
                    "operationId": "raiseAlert",
                    "requestBody": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Alert"}}},
                    },
                    "summary": "Raise an alert",
                },
            },
            "/alerts/{id}": {
                "delete": {"operationId": "deleteAlert", "responses": {"204": {"description": "Deleted"}}},
                "get": {"operationId": "showAlert", "security": [], "summary": "Show one alert"},
            },
            "/~user/files/{path}": {"put": {"operationId": "storeFile", "summary": "Store one file"}},
        },
    },
    operations=[
        "/paths/~1alerts/get",
        "/paths/~1alerts/post",
        "/paths/~1alerts~1{id}/delete",
        "/paths/~1alerts~1{id}/get",
        "/paths/~1~0user~1files~1{path}/put",
    ],
)

UNICODE_AND_CONTROL_CHARACTERS = SimpleNamespace(
    name="cafes.json",
    document={
        "info": {
            "description": "Ein Café in 東京 – カフェ ☕; team "
            "\U0001f469‍\U0001f4bb; é beside é",
            "title": 'Line one\nLine "two"\twith \\ backslash',
        },
        "openapi": "3.1.0",
        "paths": {
            "/cafés/{名前}": {
                "get": {"operationId": "showCafé", "summary": "Zeige ein Café – ü ö ß"},
                "patch": {
                    "operationId": "renameCafé",
                    "summary": "<b>rename</b> %s {0}; DROP TABLE cafes;--",
                },
            },
            "/תפריט": {
                "get": {"operationId": "showMenu", "summary": "תפריט היום"},
            },
        },
    },
    operations=[
        "/paths/~1cafés~1{名前}/get",
        "/paths/~1cafés~1{名前}/patch",
        "/paths/~1תפריט/get",
    ],
)

EMPTY_AND_NULL_VALUES = SimpleNamespace(
    name="flags.json",
    document={
        "components": {
            "schemas": {
                "Empty": {},
                "Flag": {"default": False, "nullable": True, "type": "boolean"},
            },
        },
        "info": {"": "empty key", "title": "Edge service", "x-none": None},
        "openapi": "3.0.3",
        "paths": {
            "/flags": {
                "get": {"operationId": "listFlags", "parameters": [], "security": [{}], "summary": "List flags"},
                "head": {"operationId": "checkFlags", "responses": {}},
            },
        },
    },
    operations=["/paths/~1flags/get", "/paths/~1flags/head"],
)

SWAGGER_2 = SimpleNamespace(
    name="petstore.json",
    document={
        "definitions": {"Pet": {"properties": {"name": {"type": "string"}}, "type": "object"}},
        "info": {"title": "Petstore", "version": "1.0.0"},
        "paths": {
            "/pets": {
                "get": {
                    "operationId": "listPets",
                    "responses": {
                        "200": {
                            "description": "The pets",
                            "schema": {"items": {"$ref": "#/definitions/Pet"}, "type": "array"},
                        },
                    },
                },
                "post": {
                    "operationId": "createPet",
                    "parameters": [{"in": "body", "name": "pet", "schema": {"$ref": "#/definitions/Pet"}}],
                    "responses": {"201": {"description": "Created"}},
                },
            },
        },
        "swagger": "2.0",
    },
    operations=["/paths/~1pets/get", "/paths/~1pets/post"],
)


@pytest.fixture(
    params=[
        TILDE_SLASH_AND_BRACES,
        UNICODE_AND_CONTROL_CHARACTERS,
        EMPTY_AND_NULL_VALUES,
        SWAGGER_2,
    ],
    ids=[
        "openapi-3-keys-with-tilde-slash-and-braces",
        "unicode-and-control-characters-in-values",
        "empty-containers-null-false-and-an-empty-key",
        "swagger-2-document",
    ],
)
def edge_document(request):
    """Each edge document: its name, the parsed document, and the pointers of its operations."""
    return request.param
