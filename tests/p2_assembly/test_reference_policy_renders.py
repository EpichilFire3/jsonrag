"""How a P2-assembly render handles the operation's references under each reference policy
(.spec/p2-assembly-card.md, Behaviour 2, 3 and 4; ticket #57 criteria 1 and 2).

Deref-control is the card's: langchain-core's dereference_refs inlines every occurrence, and a reference on the
expansion path becomes {} (the card's known defect). Pointers expands nothing. Inline-stub inlines each
component the first time it occurs in an operation, renders a reference on the current expansion path as
{"$circular": "<pointer>"} and any other later occurrence as {"$seen": "<pointer>"}. A budgeted policy uses the
same markers, and when the whole expansion fits its budget it keeps the whole expansion. A marker carries the
$ref as written (ledger ruling).

The hand document is built through the real OpenAPI adapter, as tests/p2_assembly/test_operation_render.py
builds its own. adoptDog references Dog twice outside a cycle, first in its request body (shallower and earlier
in member order, so any traversal meets it first), then in its 201 response. registerPedigree references
Pedigree, which references itself, in its request body and in its response. listOwners reaches Owner, whose
Kennel references Owner back. listShelterDogs inherits one path-level parameter given as a $ref. listDogs
references Dog once. The JSON serialisations parse back to the object after the first line; the other four are
checked by what their text holds.
"""

import copy
import json

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import render_operation

SHA = "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
NAME = "shelters.json"
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
JSON_SERIALISATIONS = ["pretty", "minified"]
POLICIES = ["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
STUB_MARKER_POLICIES = ["inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
EXPANDING_POLICIES = ["deref-control", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]

ADOPT_DOG = "shelters.json#/paths/~1dogs~1adoptions/post"
LIST_DOGS = "shelters.json#/paths/~1dogs/get"
REGISTER_PEDIGREE = "shelters.json#/paths/~1pedigrees/post"
LIST_OWNERS = "shelters.json#/paths/~1owners/get"
LIST_SHELTER_DOGS = "shelters.json#/paths/~1shelters~1{shelterId}~1dogs/get"

DOG = {
    "properties": {
        "microchipCode": {"description": "Fifteen-digit implant code", "type": "string"},
        "name": {"type": "string"},
    },
    "required": ["name"],
    "type": "object",
}
PEDIGREE = {
    "properties": {
        "name": {"description": "Registered pedigree name", "type": "string"},
        "sire": {"$ref": "#/components/schemas/Pedigree"},
    },
    "type": "object",
}
OWNER = {
    "properties": {
        "fullName": {"description": "Owner full legal name", "type": "string"},
        "kennel": {"$ref": "#/components/schemas/Kennel"},
    },
    "type": "object",
}
KENNEL = {
    "properties": {
        "licence": {"description": "Kennel licence number", "type": "string"},
        "owner": {"$ref": "#/components/schemas/Owner"},
    },
    "type": "object",
}
SHELTER_ID = {
    "description": "The shelter housing the dogs",
    "in": "path",
    "name": "shelterId",
    "required": True,
    "schema": {"type": "string"},
}

ADOPT_DOG_OPERATION = {
    "operationId": "adoptDog",
    "requestBody": {
        "content": {
            "application/json": {
                "example": {"name": "Biscuit the beagle"},
                "schema": {"$ref": "#/components/schemas/Dog"},
            },
        },
    },
    "responses": {
        "201": {
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Dog"}}},
            "description": "Adopted",
        },
    },
    "x-adoption-fee": "waived-for-seniors",
}
LIST_DOGS_OPERATION = {
    "operationId": "listDogs",
    "responses": {
        "200": {
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Dog"}}},
            "description": "The dogs",
        },
    },
}
REGISTER_PEDIGREE_OPERATION = {
    "operationId": "registerPedigree",
    "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Pedigree"}}}},
    "responses": {
        "201": {
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Pedigree"}}},
            "description": "Registered",
        },
    },
}
LIST_OWNERS_OPERATION = {
    "operationId": "listOwners",
    "responses": {
        "200": {
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Owner"}}},
            "description": "The owners",
        },
    },
}
LIST_SHELTER_DOGS_OPERATION = {
    "operationId": "listShelterDogs",
    "responses": {"200": {"description": "The dogs"}},
}

SHELTERS = {
    "openapi": "3.0.3",
    "info": {"title": "Shelter Adoption Service", "version": "1.4.0"},
    "paths": {
        "/dogs/adoptions": {"post": ADOPT_DOG_OPERATION},
        "/dogs": {"get": LIST_DOGS_OPERATION},
        "/pedigrees": {"post": REGISTER_PEDIGREE_OPERATION},
        "/owners": {"get": LIST_OWNERS_OPERATION},
        "/shelters/{shelterId}/dogs": {
            "parameters": [{"$ref": "#/components/parameters/ShelterId"}],
            "get": LIST_SHELTER_DOGS_OPERATION,
        },
    },
    "components": {
        "parameters": {"ShelterId": SHELTER_ID},
        "schemas": {"Dog": DOG, "Kennel": KENNEL, "Owner": OWNER, "Pedigree": PEDIGREE},
    },
}

# Inline-stub: Dog inlined at its first occurrence, the second a $seen marker.
ADOPT_DOG_WITH_MARKERS = {
    "operationId": "adoptDog",
    "requestBody": {
        "content": {
            "application/json": {
                "example": {"name": "Biscuit the beagle"},
                "schema": {
                    "properties": {
                        "microchipCode": {"description": "Fifteen-digit implant code", "type": "string"},
                        "name": {"type": "string"},
                    },
                    "required": ["name"],
                    "type": "object",
                },
            },
        },
    },
    "responses": {
        "201": {
            "content": {"application/json": {"schema": {"$seen": "#/components/schemas/Dog"}}},
            "description": "Adopted",
        },
    },
    "x-adoption-fee": "waived-for-seniors",
}
# Inline-stub: Pedigree inlined, its sire on the expansion path a $circular marker, the response's revisit a
# $seen marker once the cycle has closed.
REGISTER_PEDIGREE_WITH_MARKERS = {
    "operationId": "registerPedigree",
    "requestBody": {
        "content": {
            "application/json": {
                "schema": {
                    "properties": {
                        "name": {"description": "Registered pedigree name", "type": "string"},
                        "sire": {"$circular": "#/components/schemas/Pedigree"},
                    },
                    "type": "object",
                },
            },
        },
    },
    "responses": {
        "201": {
            "content": {"application/json": {"schema": {"$seen": "#/components/schemas/Pedigree"}}},
            "description": "Registered",
        },
    },
}
# Inline-stub: Owner and Kennel inlined, Kennel's reference back to Owner a $circular marker.
LIST_OWNERS_WITH_MARKERS = {
    "operationId": "listOwners",
    "responses": {
        "200": {
            "content": {
                "application/json": {
                    "schema": {
                        "properties": {
                            "fullName": {"description": "Owner full legal name", "type": "string"},
                            "kennel": {
                                "properties": {
                                    "licence": {"description": "Kennel licence number", "type": "string"},
                                    "owner": {"$circular": "#/components/schemas/Owner"},
                                },
                                "type": "object",
                            },
                        },
                        "type": "object",
                    },
                },
            },
            "description": "The owners",
        },
    },
}

# Deref-control: every occurrence inlined, every reference on the expansion path {}.
ADOPT_DOG_DEREFERENCED = {
    "operationId": "adoptDog",
    "requestBody": {
        "content": {
            "application/json": {
                "example": {"name": "Biscuit the beagle"},
                "schema": {
                    "properties": {
                        "microchipCode": {"description": "Fifteen-digit implant code", "type": "string"},
                        "name": {"type": "string"},
                    },
                    "required": ["name"],
                    "type": "object",
                },
            },
        },
    },
    "responses": {
        "201": {
            "content": {
                "application/json": {
                    "schema": {
                        "properties": {
                            "microchipCode": {"description": "Fifteen-digit implant code", "type": "string"},
                            "name": {"type": "string"},
                        },
                        "required": ["name"],
                        "type": "object",
                    },
                },
            },
            "description": "Adopted",
        },
    },
    "x-adoption-fee": "waived-for-seniors",
}
REGISTER_PEDIGREE_DEREFERENCED = {
    "operationId": "registerPedigree",
    "requestBody": {
        "content": {
            "application/json": {
                "schema": {
                    "properties": {
                        "name": {"description": "Registered pedigree name", "type": "string"},
                        "sire": {},
                    },
                    "type": "object",
                },
            },
        },
    },
    "responses": {
        "201": {
            "content": {
                "application/json": {
                    "schema": {
                        "properties": {
                            "name": {"description": "Registered pedigree name", "type": "string"},
                            "sire": {},
                        },
                        "type": "object",
                    },
                },
            },
            "description": "Registered",
        },
    },
}
LIST_OWNERS_DEREFERENCED = {
    "operationId": "listOwners",
    "responses": {
        "200": {
            "content": {
                "application/json": {
                    "schema": {
                        "properties": {
                            "fullName": {"description": "Owner full legal name", "type": "string"},
                            "kennel": {
                                "properties": {
                                    "licence": {"description": "Kennel licence number", "type": "string"},
                                    "owner": {},
                                },
                                "type": "object",
                            },
                        },
                        "type": "object",
                    },
                },
            },
            "description": "The owners",
        },
    },
}

# Every expanding policy: the path-level parameter copied in and its $ref expanded.
LIST_SHELTER_DOGS_EXPANDED = {
    "operationId": "listShelterDogs",
    "parameters": [
        {
            "description": "The shelter housing the dogs",
            "in": "path",
            "name": "shelterId",
            "required": True,
            "schema": {"type": "string"},
        },
    ],
    "responses": {"200": {"description": "The dogs"}},
}


def build_shelters_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the shelters document."""
    return OpenApiAdapter().build(copy.deepcopy(SHELTERS), NAME, SHA)


@pytest.fixture(scope="module")
def shelters_graph():
    """The shelters unit graph, shared by the tests that render one operation each."""
    return build_shelters_graph()


def rendered_object(text):
    """The object a JSON render holds below its method-and-path first line."""
    return json.loads(text.split("\n", 1)[1])


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_inline_stub_inlines_the_first_occurrence_of_a_component(serialisation, shelters_graph):
    text = render_operation(shelters_graph, ADOPT_DOG, "inline-stub")[serialisation].text
    assert rendered_object(text)["requestBody"]["content"]["application/json"]["schema"] == {
        "properties": {
            "microchipCode": {"description": "Fifteen-digit implant code", "type": "string"},
            "name": {"type": "string"},
        },
        "required": ["name"],
        "type": "object",
    }


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_inline_stub_renders_a_later_occurrence_outside_a_cycle_as_a_seen_marker(serialisation, shelters_graph):
    text = render_operation(shelters_graph, ADOPT_DOG, "inline-stub")[serialisation].text
    assert rendered_object(text)["responses"]["201"]["content"]["application/json"]["schema"] == {
        "$seen": "#/components/schemas/Dog"
    }


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_inline_stub_renders_a_self_reference_on_the_expansion_path_as_a_circular_marker(serialisation, shelters_graph):
    text = render_operation(shelters_graph, REGISTER_PEDIGREE, "inline-stub")[serialisation].text
    schema = rendered_object(text)["requestBody"]["content"]["application/json"]["schema"]
    assert schema["properties"]["sire"] == {"$circular": "#/components/schemas/Pedigree"}


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_inline_stub_renders_a_revisit_after_its_cycle_closed_as_a_seen_marker(serialisation, shelters_graph):
    text = render_operation(shelters_graph, REGISTER_PEDIGREE, "inline-stub")[serialisation].text
    assert rendered_object(text)["responses"]["201"]["content"]["application/json"]["schema"] == {
        "$seen": "#/components/schemas/Pedigree"
    }


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_inline_stub_renders_a_two_component_cycle_back_to_its_start_as_a_circular_marker(
    serialisation, shelters_graph
):
    text = render_operation(shelters_graph, LIST_OWNERS, "inline-stub")[serialisation].text
    schema = rendered_object(text)["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema["properties"]["kennel"]["properties"]["owner"] == {"$circular": "#/components/schemas/Owner"}


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_inline_stub_inlines_a_component_seen_in_an_earlier_operation(serialisation):
    graph = build_shelters_graph()
    render_operation(graph, ADOPT_DOG, "inline-stub")
    text = render_operation(graph, LIST_DOGS, "inline-stub")[serialisation].text
    assert rendered_object(text)["responses"]["200"]["content"]["application/json"]["schema"] == {
        "properties": {
            "microchipCode": {"description": "Fifteen-digit implant code", "type": "string"},
            "name": {"type": "string"},
        },
        "required": ["name"],
        "type": "object",
    }


@pytest.mark.parametrize(
    ("operation", "whole"),
    [
        pytest.param(ADOPT_DOG, ADOPT_DOG_WITH_MARKERS, id="adopt-dog-component-twice"),
        pytest.param(REGISTER_PEDIGREE, REGISTER_PEDIGREE_WITH_MARKERS, id="register-pedigree-self-cycle"),
        pytest.param(LIST_OWNERS, LIST_OWNERS_WITH_MARKERS, id="list-owners-two-component-cycle"),
    ],
)
@pytest.mark.parametrize("policy", STUB_MARKER_POLICIES)
@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_stub_marker_policy_render_is_the_whole_operation_with_markers(
    serialisation, policy, operation, whole, shelters_graph
):
    text = render_operation(shelters_graph, operation, policy)[serialisation].text
    assert rendered_object(text) == whole


@pytest.mark.parametrize(
    ("operation", "whole"),
    [
        pytest.param(ADOPT_DOG, ADOPT_DOG_DEREFERENCED, id="adopt-dog-component-twice"),
        pytest.param(REGISTER_PEDIGREE, REGISTER_PEDIGREE_DEREFERENCED, id="register-pedigree-self-cycle"),
        pytest.param(LIST_OWNERS, LIST_OWNERS_DEREFERENCED, id="list-owners-two-component-cycle"),
    ],
)
@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_deref_control_render_is_the_whole_operation_with_every_reference_inlined(
    serialisation, operation, whole, shelters_graph
):
    text = render_operation(shelters_graph, operation, "deref-control")[serialisation].text
    assert rendered_object(text) == whole


@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_pointers_render_leaves_every_reference_as_written(serialisation, shelters_graph):
    text = render_operation(shelters_graph, ADOPT_DOG, "pointers")[serialisation].text
    assert rendered_object(text) == {
        "operationId": "adoptDog",
        "requestBody": {
            "content": {
                "application/json": {
                    "example": {"name": "Biscuit the beagle"},
                    "schema": {"$ref": "#/components/schemas/Dog"},
                },
            },
        },
        "responses": {
            "201": {
                "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Dog"}}},
                "description": "Adopted",
            },
        },
        "x-adoption-fee": "waived-for-seniors",
    }


@pytest.mark.parametrize("policy", EXPANDING_POLICIES)
@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_expanding_policy_inlines_a_referenced_path_level_parameter(serialisation, policy, shelters_graph):
    text = render_operation(shelters_graph, LIST_SHELTER_DOGS, policy)[serialisation].text
    assert rendered_object(text) == LIST_SHELTER_DOGS_EXPANDED


@pytest.mark.parametrize(
    ("policy", "copies"),
    [
        pytest.param("pointers", 0, id="pointers-expands-nothing"),
        pytest.param("deref-control", 2, id="deref-control-inlines-both"),
        pytest.param("inline-stub", 1, id="inline-stub-inlines-the-first"),
        pytest.param("budgeted-1k", 1, id="budgeted-1k-inlines-the-first"),
        pytest.param("budgeted-4k", 1, id="budgeted-4k-inlines-the-first"),
        pytest.param("budgeted-16k", 1, id="budgeted-16k-inlines-the-first"),
    ],
)
@pytest.mark.parametrize("serialisation", SIX)
def test_component_text_occurs_once_per_inlined_copy(serialisation, policy, copies, shelters_graph):
    # The description lies only inside Dog, so it reaches the text once per inlined occurrence.
    text = render_operation(shelters_graph, ADOPT_DOG, policy)[serialisation].text
    assert text.count("Fifteen-digit implant code") == copies


@pytest.mark.parametrize("policy", STUB_MARKER_POLICIES)
@pytest.mark.parametrize("serialisation", SIX)
def test_stub_marker_render_carries_one_seen_marker_naming_the_component(serialisation, policy, shelters_graph):
    # With Dog inlined once and marked once, its pointer survives only in the marker.
    text = render_operation(shelters_graph, ADOPT_DOG, policy)[serialisation].text
    assert (text.count("$seen"), text.count("#/components/schemas/Dog")) == (1, 1)


@pytest.mark.parametrize("policy", STUB_MARKER_POLICIES)
@pytest.mark.parametrize("serialisation", SIX)
def test_stub_marker_render_carries_one_circular_and_one_seen_marker(serialisation, policy, shelters_graph):
    text = render_operation(shelters_graph, REGISTER_PEDIGREE, policy)[serialisation].text
    assert (text.count("$circular"), text.count("$seen"), text.count("#/components/schemas/Pedigree")) == (1, 1, 2)


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("serialisation", SIX)
def test_render_first_line_is_the_method_and_path_under_every_policy(serialisation, policy, shelters_graph):
    text = render_operation(shelters_graph, ADOPT_DOG, policy)[serialisation].text
    assert text.split("\n")[0] == "POST /dogs/adoptions"


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("serialisation", SIX)
def test_render_keeps_the_x_key_and_the_example_under_every_policy(serialisation, policy, shelters_graph):
    text = render_operation(shelters_graph, ADOPT_DOG, policy)[serialisation].text
    assert ["x-adoption-fee" in text, "waived-for-seniors" in text, "Biscuit the beagle" in text] == [
        True,
        True,
        True,
    ]
