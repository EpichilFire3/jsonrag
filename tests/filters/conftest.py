"""Shared by the rule-tier filter tests (.spec/p1-retrieval-build.md, Behaviour 7 and 8, Failure 16).

The filter is p1_retrieval.filters.RuleFilter over one query scope: the unit graphs of the scope's
documents and the hits of the candidates retrieval ranks, hit i being candidate i. Each graph is built
by the real OpenAPI adapter from a hand-written document, under the document's path in the workload
directory as its uri, and each hit names its document by that same path. Hits are hand-built Hit
records, the way the scorer's attribution tests build them: a leaf segment, an operation segment and a
window-512 chunk all reach the filter as a hit with its covered pointers.

A hit attributes to an operation when one of its covered pointers lies inside the operation's own
subtree, /paths/<path>/<method> (the scorer's rule, orchestrator ruling R2). A pointer under
/components, under a path item's parameters, under /info or under the root /tags attributes to none,
so its hit is never excluded. No pointer below is an ancestor of an operation, so no case rests on how
an ancestor pointer attributes.

The pets document has six operations:

    GET    /pets           tag pets    enum status: available, pending, sold
    POST   /pets           tag pets
    GET    /pets/{petId}   tag pets    (path-level parameter petId, required: true)
    DELETE /pets/{petId}   tag pets
    GET    /store/orders   tag store   enum state: placed, approved, delivered
    POST   /store/orders   tag store

Both /store/orders operations inherit the path-level header parameter region, enum emea, apac. The
root declares a third tag, admin, that no operation carries, and the Pet component schema holds an
enum, species: cat, dog, that no operation holds or references.

SEGMENTS, the leaf and operation segments of the pets document, by hit index:

    0  GET /pets
    1  POST /pets
    2  GET /pets/{petId}, with its path item's parameters
    3  DELETE /pets/{petId}, with its path item's parameters
    4  GET /store/orders, with its path item's parameters
    5  POST /store/orders, with its path item's parameters
    6  the Pet component schema                             (no operation)
    7  a leaf of the path item /pets/{petId}'s parameters   (no operation)
    8  the leaf /info/title                                 (no operation)

WINDOWS, window-512 chunks over the pets document, by hit index, with the operations each attributes to:

    0  GET /pets                                (beside the root /tags)
    1  GET /pets, POST /pets
    2  POST /pets, GET /pets/{petId}            (across two path items, beside a path item's parameters)
    3  GET /pets/{petId}, DELETE /pets/{petId}
    4  DELETE /pets/{petId}, GET /store/orders  (across two path items, beside a path item's parameters)
    5  GET /store/orders, POST /store/orders
    6  /components                              (no operation)
"""

import copy

import pytest

from jsonrag.contracts import Hit
from jsonrag.openapi import OpenApiAdapter
from p1_retrieval.filters import RuleFilter

SHA = "5f70bf18a086007016e948b04aed3b82103a36bea41755b6cddfaf10ace3c6ef"

PETS = "pets.json"
PETS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Pet shop", "version": "1.0.0"},
    "tags": [{"name": "pets"}, {"name": "store"}, {"name": "admin"}],
    "paths": {
        "/pets": {
            "get": {
                "operationId": "listPets",
                "summary": "List the animals",
                "tags": ["pets"],
                "parameters": [
                    {
                        "name": "status",
                        "in": "query",
                        "schema": {"type": "string", "enum": ["available", "pending", "sold"]},
                    }
                ],
                "responses": {"200": {"description": "The animals"}},
            },
            "post": {
                "operationId": "createPet",
                "summary": "Add an animal",
                "tags": ["pets"],
                "responses": {"201": {"description": "Added"}},
            },
        },
        "/pets/{petId}": {
            "parameters": [{"name": "petId", "in": "path", "required": True, "schema": {"type": "string"}}],
            "get": {
                "operationId": "showPet",
                "summary": "Show one animal",
                "tags": ["pets"],
                "responses": {"200": {"description": "The animal"}},
            },
            "delete": {
                "operationId": "removePet",
                "summary": "Remove one animal",
                "tags": ["pets"],
                "responses": {"204": {"description": "Removed"}},
            },
        },
        "/store/orders": {
            "parameters": [
                {"name": "region", "in": "header", "schema": {"type": "string", "enum": ["emea", "apac"]}},
            ],
            "get": {
                "operationId": "listOrders",
                "summary": "List the orders",
                "tags": ["store"],
                "parameters": [
                    {
                        "name": "state",
                        "in": "query",
                        "schema": {"type": "string", "enum": ["placed", "approved", "delivered"]},
                    }
                ],
                "responses": {"200": {"description": "The orders"}},
            },
            "post": {
                "operationId": "placeOrder",
                "summary": "Take an order",
                "tags": ["store"],
                "responses": {"201": {"description": "Taken"}},
            },
        },
    },
    "components": {
        "schemas": {
            "Pet": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "species": {"type": "string", "enum": ["cat", "dog"]},
                },
            },
        },
    },
}

SEGMENTS = (
    ("/paths/~1pets/get",),
    ("/paths/~1pets/post",),
    ("/paths/~1pets~1{petId}/get", "/paths/~1pets~1{petId}/parameters"),
    ("/paths/~1pets~1{petId}/delete", "/paths/~1pets~1{petId}/parameters"),
    ("/paths/~1store~1orders/get", "/paths/~1store~1orders/parameters"),
    ("/paths/~1store~1orders/post", "/paths/~1store~1orders/parameters"),
    ("/components/schemas/Pet",),
    ("/paths/~1pets~1{petId}/parameters/0/name",),
    ("/info/title",),
)

WINDOWS = (
    ("/tags", "/paths/~1pets/get/operationId", "/paths/~1pets/get/summary"),
    ("/paths/~1pets/get/responses", "/paths/~1pets/post/operationId"),
    (
        "/paths/~1pets/post/responses",
        "/paths/~1pets~1{petId}/parameters",
        "/paths/~1pets~1{petId}/get/operationId",
    ),
    ("/paths/~1pets~1{petId}/get/responses", "/paths/~1pets~1{petId}/delete/operationId"),
    (
        "/paths/~1pets~1{petId}/delete/responses",
        "/paths/~1store~1orders/parameters",
        "/paths/~1store~1orders/get/operationId",
    ),
    ("/paths/~1store~1orders/get/responses", "/paths/~1store~1orders/post"),
    ("/components",),
)


def make_filter(documents, hits):
    """The filter over the scope of these documents, a mapping of name to parsed document, each built
    under its name by the real adapter, and these hits, each a (document name, covered pointers) pair,
    hit i being candidate i."""
    graphs = [OpenApiAdapter().build(copy.deepcopy(document), name, SHA) for name, document in documents.items()]
    return RuleFilter(
        graphs,
        [Hit(document=name, pointers=pointers, text="hand-built hit") for name, pointers in hits],
    )


def extracted_values(selection):
    """The values of a selection's extracted constraints, each as text in lower case, sorted. The spec
    names the method, tag or enum value an extracted filter holds, but neither the key a constraint
    files it under nor the case of a method, so neither is read."""
    return sorted(str(constraint.value).casefold() for constraint in selection.extracted)


@pytest.fixture(name="build_filter")
def build_filter_fixture():
    """make_filter, for tests whose scope is not the pets document alone."""
    return make_filter


@pytest.fixture
def pets_filter():
    """Builds the filter over the pets document and hits covering the pointer sets given, in order."""

    def build(pointer_sets):
        return make_filter({PETS: PETS_DOCUMENT}, [(PETS, pointers) for pointers in pointer_sets])

    return build


@pytest.fixture
def segment_filter():
    """The filter over the pets document and SEGMENTS."""
    return make_filter({PETS: PETS_DOCUMENT}, [(PETS, pointers) for pointers in SEGMENTS])


@pytest.fixture
def window_filter():
    """The filter over the pets document and WINDOWS."""
    return make_filter({PETS: PETS_DOCUMENT}, [(PETS, pointers) for pointers in WINDOWS])


@pytest.fixture(name="extracted_values")
def extracted_values_fixture():
    """extracted_values, for tests."""
    return extracted_values
