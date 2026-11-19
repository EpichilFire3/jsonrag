"""The references an operation reaches, and whether once-per-operation and cycles-only inlining give it identical
text (.spec/p2-assembly-card.md, Behaviour 6 and 8; ticket #58 criterion 3).

Inlined coverage counts the distinct schema nodes reachable from parameters, request body and 2xx responses, each
cycle traversed once. Their string form is not given, so the reachable set is asserted by its size. Each reachable
component weighs its own `properties` count, at least 1 (Addendum 4, requirement 59), asserted as the sorted weights.

Once-per-operation inlining (inline-stub) inlines a component the first time it occurs and marks a later revisit
outside a cycle $seen; cycles-only inlining would inline that revisit again. Both mark a reference on the expansion
path. So the two texts are identical exactly when inline-stub marks no revisit $seen.

The hand document is built through the real OpenAPI adapter:
- listDogs references Dog once: one reachable, no revisit.
- adoptDog references Dog in its request body and its 201 response: one reachable, the response a revisit.
- registerPedigree references Pedigree, which references itself, in its request body and its response: one
  reachable, the response a revisit once the cycle has closed.
- listOwners reaches Owner, whose Kennel references Owner back: two reachable, the back reference on the path.
- getDog references Dog from its 200 response and Problem from its 404 response: one reachable, since a 404 is not
  a 2xx response.
- searchDogs references BreedCode from a query parameter's schema: one reachable.
- countKennels references nothing.
The fan-out document is tests/p2_assembly/test_render_node_cap.py's: every tier references the next twice, so
inline-stub marks each right-hand tier $seen, which cycles-only inlining would expand.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import measure_references

SHA = "7d865e959b2466918c9863afca942d0fb89d7c9ac0c99bafc3749504ded97730"
NAME = "pens.json"

LIST_DOGS = "pens.json#/paths/~1dogs/get"
ADOPT_DOG = "pens.json#/paths/~1dogs~1adoptions/post"
REGISTER_PEDIGREE = "pens.json#/paths/~1pedigrees/post"
LIST_OWNERS = "pens.json#/paths/~1owners/get"
GET_DOG = "pens.json#/paths/~1dogs~1{dogId}/get"
SEARCH_DOGS = "pens.json#/paths/~1dogs~1search/get"
COUNT_KENNELS = "pens.json#/paths/~1kennels~1count/get"


def schema_reference(name):
    return {"$ref": f"#/components/schemas/{name}"}


def json_content(name):
    return {"application/json": {"schema": schema_reference(name)}}


PENS = {
    "openapi": "3.0.3",
    "info": {"title": "Shelter Pens Service", "version": "1.0.0"},
    "paths": {
        "/dogs": {
            "get": {
                "operationId": "listDogs",
                "responses": {"200": {"content": json_content("Dog"), "description": "The dogs"}},
            },
        },
        "/dogs/adoptions": {
            "post": {
                "operationId": "adoptDog",
                "requestBody": {"content": json_content("Dog")},
                "responses": {"201": {"content": json_content("Dog"), "description": "Adopted"}},
            },
        },
        "/pedigrees": {
            "post": {
                "operationId": "registerPedigree",
                "requestBody": {"content": json_content("Pedigree")},
                "responses": {"201": {"content": json_content("Pedigree"), "description": "Registered"}},
            },
        },
        "/owners": {
            "get": {
                "operationId": "listOwners",
                "responses": {"200": {"content": json_content("Owner"), "description": "The owners"}},
            },
        },
        "/dogs/{dogId}": {
            "get": {
                "operationId": "getDog",
                "parameters": [{"in": "path", "name": "dogId", "required": True, "schema": {"type": "string"}}],
                "responses": {
                    "200": {"content": json_content("Dog"), "description": "The dog"},
                    "404": {"content": json_content("Problem"), "description": "No such dog"},
                },
            },
        },
        "/dogs/search": {
            "get": {
                "operationId": "searchDogs",
                "parameters": [{"in": "query", "name": "breed", "schema": schema_reference("BreedCode")}],
                "responses": {"200": {"description": "The matching dogs"}},
            },
        },
        "/kennels/count": {
            "get": {
                "operationId": "countKennels",
                "responses": {"200": {"description": "The count"}},
            },
        },
    },
    "components": {
        "schemas": {
            "BreedCode": {"description": "Kennel club breed code", "type": "string"},
            "Dog": {
                "properties": {"name": {"description": "Registered call name", "type": "string"}},
                "type": "object",
            },
            "Kennel": {
                "properties": {
                    "licence": {"description": "Kennel licence number", "type": "string"},
                    "owner": schema_reference("Owner"),
                },
                "type": "object",
            },
            "Owner": {
                "properties": {
                    "fullName": {"description": "Owner full legal name", "type": "string"},
                    "kennel": schema_reference("Kennel"),
                },
                "type": "object",
            },
            "Pedigree": {
                "properties": {
                    "name": {"description": "Registered pedigree name", "type": "string"},
                    "sire": schema_reference("Pedigree"),
                },
                "type": "object",
            },
            "Problem": {
                "properties": {"detail": {"description": "Why no dog was found", "type": "string"}},
                "type": "object",
            },
        },
    },
}

FAN_OUT_SHA = "b5bb9d8014a0f9b1d61e21e796d78dccdf1352f23cd32812f4850b878ae4944c"
FAN_OUT_NAME = "fanout.json"
FAN_OUT_TIERS = 22
LIST_TIERS = "fanout.json#/paths/~1tiers/get"

FAN_OUT = {
    "openapi": "3.0.3",
    "info": {"title": "Tier Fan-out Service", "version": "0.9.0"},
    "paths": {
        "/tiers": {
            "get": {
                "operationId": "listTiers",
                "responses": {"200": {"content": json_content("Tier0"), "description": "The tiers"}},
            },
        },
    },
    "components": {
        "schemas": {
            **{
                f"Tier{tier}": {
                    "properties": {
                        "left": schema_reference(f"Tier{tier + 1}"),
                        "right": schema_reference(f"Tier{tier + 1}"),
                    },
                    "type": "object",
                }
                for tier in range(FAN_OUT_TIERS)
            },
            f"Tier{FAN_OUT_TIERS}": {"type": "string"},
        },
    },
}


@pytest.fixture(scope="module")
def pens_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the pens document."""
    return OpenApiAdapter().build(copy.deepcopy(PENS), NAME, SHA)


@pytest.mark.parametrize(
    ("operation", "reachable"),
    [
        pytest.param(LIST_DOGS, 1, id="list-dogs-one-reference"),
        pytest.param(ADOPT_DOG, 1, id="adopt-dog-request-body-and-response-once"),
        pytest.param(REGISTER_PEDIGREE, 1, id="register-pedigree-self-cycle-once"),
        pytest.param(LIST_OWNERS, 2, id="list-owners-two-component-cycle-once"),
        pytest.param(GET_DOG, 1, id="get-dog-404-not-reachable"),
        pytest.param(SEARCH_DOGS, 1, id="search-dogs-parameter-schema"),
        pytest.param(COUNT_KENNELS, 0, id="count-kennels-no-reference"),
    ],
)
def test_reachable_components_are_counted_once_from_parameters_request_body_and_2xx_responses(
    operation, reachable, pens_graph
):
    assert len(measure_references(pens_graph, operation).reachable) == reachable


@pytest.mark.parametrize(
    ("operation", "weights"),
    [
        pytest.param(LIST_DOGS, [1], id="list-dogs-dog-one-property"),
        pytest.param(REGISTER_PEDIGREE, [2], id="register-pedigree-two-properties-once"),
        pytest.param(LIST_OWNERS, [2, 2], id="list-owners-two-components-two-properties-each"),
        pytest.param(SEARCH_DOGS, [1], id="search-dogs-no-properties-weighs-one"),
        pytest.param(COUNT_KENNELS, [], id="count-kennels-no-reference"),
    ],
)
def test_reachable_components_weigh_their_own_property_count_at_least_one(operation, weights, pens_graph):
    # Addendum 4, requirement 59: a reachable component weighs its own `properties` count, at least 1.
    assert sorted(measure_references(pens_graph, operation).weights.values()) == weights


@pytest.mark.parametrize(
    ("operation", "is_same"),
    [
        pytest.param(LIST_DOGS, True, id="list-dogs-no-revisit"),
        pytest.param(ADOPT_DOG, False, id="adopt-dog-response-revisit"),
        pytest.param(REGISTER_PEDIGREE, False, id="register-pedigree-revisit-after-cycle"),
        pytest.param(LIST_OWNERS, True, id="list-owners-cycle-only"),
        pytest.param(GET_DOG, True, id="get-dog-two-components-once-each"),
        pytest.param(COUNT_KENNELS, True, id="count-kennels-no-reference"),
    ],
)
def test_cycles_only_inlining_gives_the_same_text_exactly_when_inline_stub_marks_no_revisit(
    operation, is_same, pens_graph
):
    assert measure_references(pens_graph, operation).is_cycles_only_same is is_same


def test_fan_out_operation_does_not_give_the_same_text_under_cycles_only_inlining():
    graph = OpenApiAdapter().build(copy.deepcopy(FAN_OUT), FAN_OUT_NAME, FAN_OUT_SHA)
    assert measure_references(graph, LIST_TIERS).is_cycles_only_same is False
