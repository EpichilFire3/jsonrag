"""Shared by the baseline chunker tests (.spec/p1-retrieval-build.md, Behaviour 3 and 8).

window-512 and recursive-json cut chunks from a document's raw text and emit hits directly, each hit
covering the minimal set of RFC 6901 JSON Pointers its chunk covers. Two checks recur for both chunkers,
so they live here as plain functions, handed to tests by fixtures the way tests/conftest.py hands out
read_version: which covered pointers name nothing in the original document, and which operations no hit
covers. They are written from RFC 6901 and requirement 20 rather than taken from a helper of the product
or evaluation package, so a slip the chunkers' locator shares with such a helper cannot pass here.

An operation is the subtree /paths/<path>/<method> (.spec/p1-harness-core.md, requirement 20). The union
of a document's hits covers an operation when one of its covered pointers is the operation, lies inside
it, or contains it, because a minimal set names a wholly covered subtree by its root.

The edge documents are small hand-written API descriptions, each with the operations it holds. Their keys
are sorted at every level, so the minified text lists the leaves in one order whether or not the minifier
sorts keys. They carry the inputs the edge-case checklist names for a document: keys with ~, / and braces,
non-ASCII and control characters, empty containers, null, false and an empty key, and a Swagger 2.0 root.
"""

import re
from types import SimpleNamespace

import pytest

ARRAY_INDEX = re.compile(r"0|[1-9][0-9]*")
MISSING = object()


def resolve(document, pointer):
    """The value an RFC 6901 JSON Pointer names in the document, or MISSING when it names none. Each
    reference token is unescaped ~1 to / first and ~0 to ~ second; an array index is 0 or a number without
    a leading zero, below the array's length."""
    if pointer == "":
        return document
    if not pointer.startswith("/"):
        return MISSING
    value = document
    for token in pointer[1:].split("/"):
        key = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, dict) and key in value:
            value = value[key]
        elif isinstance(value, list) and ARRAY_INDEX.fullmatch(key) and int(key) < len(value):
            value = value[int(key)]
        else:
            return MISSING
    return value


def contains(ancestor, pointer):
    """Whether pointer is ancestor or lies inside it, comparing whole reference tokens."""
    return ancestor == "" or pointer == ancestor or pointer.startswith(f"{ancestor}/")


def unresolved_pointers(hits, document):
    """Every covered pointer of the hits that names nothing in the document, in hit order."""
    return [pointer for hit in hits for pointer in hit.pointers if resolve(document, pointer) is MISSING]


def uncovered_operations(hits, operations):
    """The operations, given as pointers, that no covered pointer of any hit is, lies inside or contains."""
    covered = {pointer for hit in hits for pointer in hit.pointers}
    return [
        operation
        for operation in operations
        if not any(contains(operation, pointer) or contains(pointer, operation) for pointer in covered)
    ]


@pytest.fixture(name="unresolved_pointers")
def unresolved_pointers_fixture():
    """unresolved_pointers, for tests: the covered pointers that do not resolve in the document."""
    return unresolved_pointers


@pytest.fixture(name="uncovered_operations")
def uncovered_operations_fixture():
    """uncovered_operations, for tests: the operations the union of the hits' covered sets misses."""
    return uncovered_operations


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
