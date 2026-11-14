"""Shared by the graph partition tests (.spec/p1-retrieval-build.md, Behaviour 3 and 8).

The operation, operation+component and leaf partitions read the unit graph, so each test builds its graph
from a hand-written API description through the real OpenAPI adapter, the way tests/openapi does, named by
the path a workload directory would give it: that name is the document part of every unit id and the
document a hit carries (orchestrator ruling R12g). The adapter gets a deep copy, so no test can change a
document another test reads.

The pointer oracles (RFC 6901 resolution, the leaf walk, unresolved_pointers and uncovered_operations) are
tests/conftest.py's, shared with the chunking and OpenAPI tests. The two checks only these tests make are
built on them here, handed out by fixtures:

- declared_operations: an operation is the subtree /paths/<path>/<method> for the eight HTTP methods (R13a);
  a path key starting with x- is an extension, not a path.
- leaf_of: a hit covers a leaf when one of its pointers is the leaf or contains it, comparing whole reference
  tokens. A minimal set names a wholly covered subtree by its root, so the hit of a leaf that is the only
  member of its parent may name that parent; the one document leaf a hit covers is the check that holds
  either way.

The hand documents are the inputs the edge-case checklist names for an API description: a 3.0 document with
path-level parameters, one overridden, and reusable parameters and responses beside its component schemas; a
2.0 document with definitions; reference cycles, a self-reference, a dangling, a remote and an extension
reference, and a reference into a component's property; keys that RFC 9535 escapes; empty containers, null,
false, zero and an empty string; a document without operations; and a 3.1 document with non-ASCII, tilde and
brace path keys.
"""

import copy
from types import SimpleNamespace

import pytest

from jsonrag.openapi import OpenApiAdapter
from operation_parts import returning

SHA = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")


def build_graph(document, uri):
    """The unit graph the OpenAPI adapter builds from a copy of the document, named uri."""
    return OpenApiAdapter().build(copy.deepcopy(document), uri, SHA)


@pytest.fixture(name="build_graph", scope="session")
def build_graph_fixture():
    """build_graph, for tests: the adapter's unit graph of a hand document under a name."""
    return build_graph


@pytest.fixture(name="leaf_of", scope="session")
def leaf_of_fixture(json_pointers):
    """leaf_of, for tests: the one document leaf a hit's pointers cover, or a tuple of every leaf they cover
    when that is not exactly one, so a hit covering none or several shows as what it covers."""

    def leaf_of(document, hit):
        covered = tuple(
            leaf
            for leaf in json_pointers.document_leaves(document)
            if any(json_pointers.contains(pointer, leaf) for pointer in hit.pointers)
        )
        return covered[0] if len(covered) == 1 else covered

    return leaf_of


@pytest.fixture(name="declared_operations", scope="session")
def declared_operations_fixture(json_pointers):
    """declared_operations, for tests: the pointer of every operation a document declares,
    /paths/<path>/<method>."""

    def declared_operations(document):
        return [
            f"/paths/{json_pointers.escape(path)}/{method}"
            for path, item in document.get("paths", {}).items()
            if isinstance(item, dict) and not str(path).startswith("x-")
            for method in item
            if method in METHODS
        ]

    return declared_operations


# Petstore-shaped 3.0. /pets/{petId} declares two path-level parameters; get and delete inherit both, put
# redeclares petId with the same name and in and inherits only X-Tenant. Every operation's path item holds a
# second member, every component schema has a sibling, and each parameter has two or more members, so each
# operation and component segment has exactly one minimal covered set. Pet is referenced by three
# operations; Problem only through the reusable response Problem; the reusable parameter Limit references no
# schema.
PETSTORE_3 = SimpleNamespace(
    name="petstore-3.0.json",
    document={
        "openapi": "3.0.3",
        "info": {"title": "Petstore", "version": "1.0.0"},
        "paths": {
            "/pets": {
                "get": {
                    "operationId": "listPets",
                    "parameters": [{"$ref": "#/components/parameters/Limit"}],
                    "responses": {
                        "200": {
                            "description": "The pets",
                            "content": {
                                "application/json": {
                                    "schema": {"type": "array", "items": {"$ref": "#/components/schemas/Pet"}},
                                },
                            },
                        },
                    },
                },
                "post": {
                    "operationId": "createPet",
                    "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Pet"}}}},
                    "responses": {
                        "201": {"description": "Created"},
                        "default": {"$ref": "#/components/responses/Problem"},
                    },
                },
            },
            "/pets/{petId}": {
                "parameters": [
                    {
                        "name": "petId",
                        "in": "path",
                        "required": True,
                        "description": "The pet to act on",
                        "schema": {"type": "string"},
                    },
                    {"name": "X-Tenant", "in": "header", "description": "The tenant", "schema": {"type": "string"}},
                ],
                "get": returning("#/components/schemas/Pet", "showPet", "The pet"),
                "delete": {
                    "operationId": "deletePet",
                    "responses": {"204": {"description": "Deleted"}, "404": {"description": "No such pet"}},
                },
                "put": {
                    "operationId": "replacePet",
                    "parameters": [
                        {
                            "name": "petId",
                            "in": "path",
                            "required": True,
                            "description": "The pet to replace",
                            "schema": {"type": "string"},
                        },
                    ],
                    "responses": {"200": {"description": "Replaced"}, "400": {"description": "Invalid"}},
                },
            },
        },
        "components": {
            "schemas": {
                "Pet": {
                    "type": "object",
                    "required": ["name"],
                    "properties": {"name": {"type": "string"}, "tag": {"type": "string"}},
                },
                "Problem": {
                    "type": "object",
                    "properties": {"title": {"type": "string"}, "status": {"type": "integer"}},
                },
            },
            "parameters": {"Limit": {"name": "limit", "in": "query", "schema": {"type": "integer"}}},
            "responses": {
                "Problem": {
                    "description": "A problem",
                    "content": {"application/problem+json": {"schema": {"$ref": "#/components/schemas/Problem"}}},
                },
            },
        },
    },
)

# Petstore-shaped 2.0: definitions are the component schemas; Error is referenced only through the reusable
# response NotFound. Every value is a string.
SWAGGER_2 = SimpleNamespace(
    name="petstore-2.0.json",
    document={
        "swagger": "2.0",
        "info": {"title": "Petstore", "version": "1.0.0"},
        "paths": {
            "/pets": {
                "get": {
                    "operationId": "listPets",
                    "responses": {
                        "200": {
                            "description": "The pets",
                            "schema": {"type": "array", "items": {"$ref": "#/definitions/Pet"}},
                        },
                        "404": {"$ref": "#/responses/NotFound"},
                    },
                },
                "post": {
                    "operationId": "createPet",
                    "parameters": [{"in": "body", "name": "pet", "schema": {"$ref": "#/definitions/Pet"}}],
                    "responses": {"201": {"description": "Created"}},
                },
            },
        },
        "definitions": {
            "Pet": {"type": "object", "properties": {"name": {"type": "string"}}},
            "Error": {"type": "object", "properties": {"message": {"type": "string"}}},
        },
        "parameters": {"Limit": {"in": "query", "name": "limit", "type": "integer"}},
        "responses": {"NotFound": {"description": "No such pet", "schema": {"$ref": "#/definitions/Error"}}},
    },
)

# Node references itself and Link, and Link references Node back. post holds a reference inside an x-
# extension, a dangling reference and a remote one; /names/get references a property inside Node.
REFERENCES = SimpleNamespace(
    name="references.json",
    document={
        "openapi": "3.0.3",
        "info": {"title": "References", "version": "1.0.0"},
        "paths": {
            "/nodes": {
                "get": returning("#/components/schemas/Node", "listNodes"),
                "post": {
                    "operationId": "createNode",
                    "x-sample": {"$ref": "#/components/schemas/Hidden"},
                    "requestBody": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Missing"}}},
                    },
                    "responses": {
                        "200": {
                            "description": "Created",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "https://schemas.example.test/node.json#/Node"},
                                },
                            },
                        },
                    },
                },
            },
            "/names": {"get": returning("#/components/schemas/Node/properties/name", "listNames")},
        },
        "components": {
            "schemas": {
                "Node": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "next": {"$ref": "#/components/schemas/Node"},
                        "link": {"$ref": "#/components/schemas/Link"},
                    },
                },
                "Link": {"type": "object", "properties": {"node": {"$ref": "#/components/schemas/Node"}}},
                "Hidden": {"type": "string", "format": "uuid"},
            },
        },
    },
)

# Keys whose RFC 9535 Normalized Path needs escapes, or deliberately has none, beside title and version so
# each has a sibling; an array of arrays; a response named by digits beside an array index; and a schema
# property named "0".
ESCAPES = SimpleNamespace(
    name="escapes.json",
    document={
        "openapi": "3.0.3",
        "info": {
            "title": "Escapes",
            "version": "1.0.0",
            "": "empty key",
            "x-it's": "apostrophe",
            "x-back\\slash": "backslash",
            'x-quote"d': "double quote",
            "x-a~b/c": "tilde and slash",
            "x-line\nbreak": "line feed",
            "x-tab\there": "tab",
            "x-carriage\rreturn": "carriage return",
            "x-form\ffeed": "form feed",
            "x-back\bspace": "backspace",
            "x-vertical\x0btab": "vertical tab",
            "x-null\x00byte": "null byte",
            "x-unit\x1fseparator": "unit separator",
            "x-delete\x7f": "delete",
            "x-café 東京 ☕": "non-ascii",
            "x-matrix": [["a", "b"], ["c", "d"]],
        },
        "paths": {
            "/pets/{petId}": {
                "parameters": [
                    {"in": "path", "name": "petId", "required": True, "schema": {"type": "string"}},
                    {"in": "header", "name": "X-Tenant", "schema": {"type": "string"}},
                ],
                "get": {
                    "operationId": "showPet",
                    "responses": {
                        "200": {
                            "description": "The pet",
                            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Pet"}}},
                        },
                        "404": {"description": "No such pet"},
                    },
                },
            },
        },
        "components": {
            "schemas": {
                "Pet": {"type": "object", "properties": {"0": {"type": "string"}, "1": {"type": "integer"}}},
            },
        },
    },
)

# Values that are present though empty or false: null, zero, false, an empty string, empty objects and an
# empty array, among them the empty object inside an array.
EMPTY_AND_NULL = SimpleNamespace(
    name="flags.json",
    document={
        "openapi": "3.0.3",
        "info": {"title": "Edge service", "version": "1.0.0", "x-none": None, "x-zero": 0, "x-empty": {}},
        "paths": {
            "/flags": {
                "get": {"operationId": "listFlags", "parameters": [], "security": [{}], "summary": ""},
                "head": {"operationId": "checkFlags", "responses": {}},
            },
        },
        "components": {
            "schemas": {
                "Empty": {"properties": {}, "type": "object"},
                "Flag": {"default": False, "nullable": True, "type": "boolean"},
            },
        },
    },
)

# No operation at all: paths is empty and only component schemas follow.
NO_PATHS = SimpleNamespace(
    name="schemas-only.json",
    document={
        "openapi": "3.0.3",
        "info": {"title": "Schemas only", "version": "1.0.0"},
        "paths": {},
        "components": {
            "schemas": {
                "Pet": {"type": "object", "properties": {"name": {"type": "string"}}},
                "Tag": {"type": "string", "enum": ["a", "b"]},
            },
        },
    },
)

# OpenAPI 3.1 with a type array, non-ASCII and brace path keys, a path key with a tilde, and text that
# would matter if interpolated.
UNICODE_3_1 = SimpleNamespace(
    name="cafes.json",
    document={
        "openapi": "3.1.0",
        "info": {"title": "Cafés", "version": "1.0.0", "summary": "Ein Café in 東京 ☕"},
        "paths": {
            "/cafés/{名前}": {
                "get": returning("#/components/schemas/Café", "showCafé", "Ein Café"),
                "patch": {
                    "operationId": "renameCafé",
                    "summary": "<b>rename</b> %s {0}; DROP TABLE cafes;--",
                    "responses": {"200": {"description": "Renamed"}},
                },
            },
            "/~user/files/{path}": {"put": {"operationId": "storeFile", "responses": {"204": {"description": "Stored"}}}},
        },
        "components": {
            "schemas": {"Café": {"type": ["object", "null"], "properties": {"name": {"type": "string"}}}},
        },
    },
)


@pytest.fixture(
    params=[PETSTORE_3, SWAGGER_2, REFERENCES, ESCAPES, EMPTY_AND_NULL, NO_PATHS, UNICODE_3_1],
    ids=[
        "openapi-3-0-path-parameters-and-reusable-components",
        "swagger-2-0-definitions",
        "cyclic-dangling-remote-and-extension-references",
        "keys-rfc-9535-escapes",
        "empty-containers-null-false-zero-and-empty-string",
        "no-operations",
        "openapi-3-1-unicode-and-tilde-paths",
    ],
)
def hand_document(request):
    """Each hand document: its name and the parsed document."""
    return request.param


@pytest.fixture(scope="session")
def hand_documents():
    """Every hand document by attribute, for a test that reads one in particular. No test changes one: the
    adapter only ever sees a copy."""
    return SimpleNamespace(
        petstore_3=PETSTORE_3,
        swagger_2=SWAGGER_2,
        references=REFERENCES,
        escapes=ESCAPES,
        empty_and_null=EMPTY_AND_NULL,
        no_paths=NO_PATHS,
        unicode_3_1=UNICODE_3_1,
    )
