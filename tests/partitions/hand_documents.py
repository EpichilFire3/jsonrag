"""The hand documents of the partition tests are the inputs the edge-case checklist names for an API description: a 3.0 document with
path-level parameters, one overridden, and reusable parameters and responses beside its component schemas; a
2.0 document with definitions; reference cycles, a self-reference, a dangling, a remote and an extension
reference, and a reference into a component's property; keys that RFC 9535 escapes; empty containers, null,
false, zero and an empty string; a document without operations; and a 3.1 document with non-ASCII, tilde and
brace path keys.
"""

from types import SimpleNamespace

import pytest
from operation_parts import returning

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
            "/~user/files/{path}": {
                "put": {"operationId": "storeFile", "responses": {"204": {"description": "Stored"}}}
            },
        },
        "components": {
            "schemas": {"Café": {"type": ["object", "null"], "properties": {"name": {"type": "string"}}}},
        },
    },
)

# Each hand document with the id of the partition it stands for, for the tables of the partition tests.
HAND_DOCUMENTS = [
    pytest.param(PETSTORE_3, id="openapi-3-0-path-parameters-and-reusable-components"),
    pytest.param(SWAGGER_2, id="swagger-2-0-definitions"),
    pytest.param(REFERENCES, id="cyclic-dangling-remote-and-extension-references"),
    pytest.param(ESCAPES, id="keys-rfc-9535-escapes"),
    pytest.param(EMPTY_AND_NULL, id="empty-containers-null-false-zero-and-empty-string"),
    pytest.param(NO_PATHS, id="no-operations"),
    pytest.param(UNICODE_3_1, id="openapi-3-1-unicode-and-tilde-paths"),
]
