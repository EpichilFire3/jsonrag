"""A hit in an item that operations inherit from their path item names the operations that inherit it (core-promotion spec,
requirement 77). An operation's own parameter of the same name and place replaces the path's; a reference that does not
resolve has neither, whatever is written beside it.
"""

import json

import pytest

from jsonrag import OpenAPI30Retriever

DONE = {"200": {"description": "Done"}}


def declare(place, description):
    return {"name": "limit", "in": place, "description": description, "schema": {"type": "string"}}


ZOO = {
    "openapi": "3.0.3",
    "info": {"title": "Zoo", "version": "1.0.0"},
    "paths": {
        "/cages": {
            "summary": "Holds one ibex",
            "parameters": [
                {
                    "name": "limit",
                    "in": "query",
                    "description": "One zebra",
                    "schema": {"type": "string", "description": "Counts each okapi"},
                }
            ],
            "get": {"responses": DONE},
            "put": {"parameters": [declare("query", "Its own")], "responses": DONE},
        },
        "/fields": {
            "parameters": [declare("query", "One quagga")],
            "get": {"parameters": [declare("header", "Another place")], "responses": DONE},
            "put": {"parameters": [declare("query", "Its own")], "responses": DONE},
        },
        "/ponds": {
            "parameters": [declare("query", "One tapir")],
            "get": {
                "parameters": [{"$ref": "#/components/parameters/missing", "name": "limit", "in": "query"}],
                "responses": DONE,
            },
        },
    },
}


@pytest.fixture(scope="module")
def zoo():
    return OpenAPI30Retriever(json.dumps(ZOO))


@pytest.mark.parametrize(
    ("keyword", "match", "operation"),
    [
        pytest.param("zebra", "/paths/~1cages/parameters/0/description", "/paths/~1cages/get", id="in-the-parameter"),
        pytest.param(
            "okapi", "/paths/~1cages/parameters/0/schema/description", "/paths/~1cages/get", id="deeper-inside-it"
        ),
        pytest.param(
            "quagga",
            "/paths/~1fields/parameters/0/description",
            "/paths/~1fields/get",
            id="same-name-in-another-place-does-not-replace-it",
        ),
        pytest.param(
            "tapir",
            "/paths/~1ponds/parameters/0/description",
            "/paths/~1ponds/get",
            id="reference-that-does-not-resolve-does-not-replace-it",
        ),
    ],
)
def test_hit_in_an_inherited_parameter_names_the_operations_that_inherit_it(zoo, keyword, match, operation):
    assert [(hit.matches, hit.reached_by) for hit in zoo.search(keyword)] == [((match,), (operation,))]


def test_hit_outside_the_inherited_items_names_no_operation(zoo):
    assert [(hit.matches, hit.reached_by) for hit in zoo.search("ibex")] == [(("/paths/~1cages/summary",), ())]
