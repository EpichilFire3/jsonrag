"""Stage 2a field reachability: whether a gold field's content is visible in the render of its gold operation
(.spec/p2-assembly-card.md, Behaviour 9; Addendum 1, requirement 41; Addendum 7, requirements 68 and 69; Failure and
edge behaviour 31 and 55; ticket #59 criteria 1 to 3).

A gold field pointer is a plain RFC 6901 pointer into its document, as a query's gold_pointer is. It is judged in the
render of its own gold operation under each reference policy and serialisation, never in another render or in the
whole document. A field in the operation itself or in a path-level parameter the render copies is visible; one under
a component the render inlined is visible, and stays visible when the component is later shown as `$seen` or
`$circular`; one behind `$omitted` or an unexpanded `$ref` is not. A field whose own node is a `$ref` counts only when
that reference is expanded: its target, along a chain of references, is inlined in the render; a bare `$ref`, a
description beside it, or a site cut as `$omitted` do not count, unless the same target is inlined elsewhere in the
same render (requirement 68). A path-level parameter the operation overrides is not copied, so it does not count. A
render with no text (over the node cap, or a library failure) shows nothing. The budgets are the three budgeted
policies, so one result per policy is one per policy and budget. Only a budgeted policy can judge differently by
serialisation, since its kept pass is chosen on each serialisation's own text (requirement 69). The single-render
tests below judge the minified render unless they name another.

The hand documents are built through the real OpenAPI adapter, as tests/p2_assembly/test_reference_policy_renders.py
builds its own. Passes expand depth-first in member order, the request body before the responses, and a site cut as
`$omitted` does not mark its target seen (tests/p2_assembly/test_budgeted_renders.py, transfers):
- rescues.json. adoptDog references Dog twice outside a cycle (request body, then 201 response), so the stub-marker
  policies inline Dog first and mark the second $seen. registerPedigree references Pedigree, which references itself:
  its sire is $circular. listOwners reaches Owner, whose Kennel references Owner back as $circular. listDogs
  references Dog once. getDogRecord reaches DogRecord, whose lineage references Lineage, a description of 1,500 words
  of "hello" (1,500 o200k_base tokens): under budgeted-1k the pass with Lineage inlined is over 1,000 tokens and the
  pass above it is not, so Lineage is $omitted; under budgeted-4k the whole expansion fits. getKennelHistory holds the
  1,500 words in its own description and references Dog: under budgeted-1k even the unexpanded render is over budget,
  so it is sent whole with Dog unexpanded; under budgeted-4k Dog is inlined. listShelterDogs inherits one path-level
  parameter given as a $ref. DogLicence is reached by nothing; its name extends Dog's.
- registry.json. getManifest reaches Manifest, which holds a property named $ref: deref-control is a library failure
  there (requirement 55), and the other policies render it as usual.
- fanout.json. listTiers reaches a fan-out of 22 tiers: its deref-control render passes the node cap (requirement 31).
- clubs.json. enterShow's request body references Entry, whose history references Lineage (the 1,500 words) and
  whose tag references Tag; its 201 response references Tag. Pass 1 inlines Entry, cuts both of its references as
  $omitted and inlines the response's Tag; pass 2 inlines Lineage and is over 1,000 tokens. So budgeted-1k keeps
  pass 1: Entry's tag is cut but Tag is inlined elsewhere in the render, Entry's history is cut and Lineage is
  inlined nowhere, as requirement 68's IngressClassSpec example. getCurrentTag's response is a $ref to Tag with a
  description beside it. listKennelDogs overrides its path's kennelId parameter and inherits its breed parameter.
  getShowResults references ShowResults, a schema nested eight properties deep over 40 integer leaves: minified it
  is a few hundred tokens, but flat-paths writes each leaf's whole path on its line, well over 1,000 tokens, so
  budgeted-1k keeps the pass with ShowResults inlined under minified and the unexpanded pass under flat-paths.
- aliases.json. getRegistration's response references LineageAlias, which is itself a $ref to Lineage: under
  budgeted-1k the chain is not inlined to its end, under budgeted-4k it is.

judge_field judges a gold field in the renders measure() made of its gold operation, so each Measurements below
measures the operation with has_gold_field before judging. The stage_2a_fields table has one row per result, one per
pointer, policy and serialisation, its visibility written "visible" or "not-visible". The stage_2a_reachability table
is judged on minified rows only: one row per (workload, policy), sorted by workload then policy, `pointers` counting
the renders with text, its share a decimal with four decimals (empty when `pointers` is 0), and `no_text` counting
the over-cap and library-failure renders left out of the share.
"""

import copy

import pytest
from pairing import paired

from jsonrag.openapi import OpenApiAdapter
from p1_retrieval.partitions import copied_parameter_pointers
from p2_assembly.operation import find_operation, is_field_visible, render_operation
from p2_assembly.stage_2a import Document, FieldResult, FieldTarget, Measurements

POLICIES = ["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
STUB_MARKER_POLICIES = ["inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
EXPANDING_POLICIES = ["deref-control", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
JUDGED = "minified"

HELLO_1500 = " ".join(["hello"] * 1500)

RESCUES_SHA = "7d865e959b2466918c9863afca942d0fb89d7c9ac0c99bafc3749504ded97730"
RESCUES_NAME = "rescues.json"
ADOPT_DOG = "rescues.json#/paths/~1dogs~1adoptions/post"
LIST_DOGS = "rescues.json#/paths/~1dogs/get"
GET_DOG_RECORD = "rescues.json#/paths/~1dogs~1{dogId}~1record/get"
GET_KENNEL_HISTORY = "rescues.json#/paths/~1kennels~1history/get"
REGISTER_PEDIGREE = "rescues.json#/paths/~1pedigrees/post"
LIST_OWNERS = "rescues.json#/paths/~1owners/get"
LIST_SHELTER_DOGS = "rescues.json#/paths/~1shelters~1{shelterId}~1dogs/get"

DOG_MICROCHIP = "/components/schemas/Dog/properties/microchipCode/description"
DOG_LICENCE_NUMBER = "/components/schemas/DogLicence/properties/number/description"
DOG_RECORD_NAME = "/components/schemas/DogRecord/properties/name/description"
LINEAGE = "/components/schemas/Lineage/description"
PEDIGREE_NAME = "/components/schemas/Pedigree/properties/name/description"
OWNER_FULL_NAME = "/components/schemas/Owner/properties/fullName/description"
KENNEL_LICENCE = "/components/schemas/Kennel/properties/licence/description"
SHELTER_ID_DESCRIPTION = "/components/parameters/ShelterId/description"
ADOPTION_FEE = "/paths/~1dogs~1adoptions/post/x-adoption-fee"
ADOPTION_EXAMPLE_NAME = "/paths/~1dogs~1adoptions/post/requestBody/content/application~1json/example/name"
LIST_DOGS_OPERATION_ID = "/paths/~1dogs/get/operationId"
HISTORY_DESCRIPTION = "/paths/~1kennels~1history/get/description"
SHELTER_PARAMETER = "/paths/~1shelters~1{shelterId}~1dogs/parameters/0"
LIST_DOGS_SCHEMA = "/paths/~1dogs/get/responses/200/content/application~1json/schema"
HISTORY_SCHEMA = "/paths/~1kennels~1history/get/responses/200/content/application~1json/schema"

RESCUES = {
    "openapi": "3.0.3",
    "info": {"title": "Rescue Adoption Service", "version": "2.1.0"},
    "paths": {
        "/dogs/adoptions": {
            "post": {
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
            },
        },
        "/dogs": {
            "get": {
                "operationId": "listDogs",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Dog"}}},
                        "description": "The dogs",
                    },
                },
            },
        },
        "/dogs/{dogId}/record": {
            "get": {
                "operationId": "getDogRecord",
                "parameters": [{"in": "path", "name": "dogId", "required": True, "schema": {"type": "string"}}],
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/DogRecord"}}},
                        "description": "The dog's record",
                    },
                },
            },
        },
        "/kennels/history": {
            "get": {
                "description": HELLO_1500,
                "operationId": "getKennelHistory",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Dog"}}},
                        "description": "The founding dog",
                    },
                },
            },
        },
        "/pedigrees": {
            "post": {
                "operationId": "registerPedigree",
                "requestBody": {
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Pedigree"}}},
                },
                "responses": {
                    "201": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Pedigree"}}},
                        "description": "Registered",
                    },
                },
            },
        },
        "/owners": {
            "get": {
                "operationId": "listOwners",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Owner"}}},
                        "description": "The owners",
                    },
                },
            },
        },
        "/shelters/{shelterId}/dogs": {
            "parameters": [{"$ref": "#/components/parameters/ShelterId"}],
            "get": {
                "operationId": "listShelterDogs",
                "responses": {"200": {"description": "The dogs"}},
            },
        },
    },
    "components": {
        "parameters": {
            "ShelterId": {
                "description": "The shelter housing the dogs",
                "in": "path",
                "name": "shelterId",
                "required": True,
                "schema": {"type": "string"},
            },
        },
        "schemas": {
            "Dog": {
                "properties": {
                    "microchipCode": {"description": "Fifteen-digit implant code", "type": "string"},
                    "name": {"type": "string"},
                },
                "required": ["name"],
                "type": "object",
            },
            "DogLicence": {
                "properties": {"number": {"description": "Council licence number", "type": "string"}},
                "type": "object",
            },
            "DogRecord": {
                "properties": {
                    "lineage": {"$ref": "#/components/schemas/Lineage"},
                    "name": {"description": "Registered call name", "type": "string"},
                },
                "type": "object",
            },
            "Kennel": {
                "properties": {
                    "licence": {"description": "Kennel licence number", "type": "string"},
                    "owner": {"$ref": "#/components/schemas/Owner"},
                },
                "type": "object",
            },
            "Lineage": {"description": HELLO_1500, "type": "string"},
            "Owner": {
                "properties": {
                    "fullName": {"description": "Owner full legal name", "type": "string"},
                    "kennel": {"$ref": "#/components/schemas/Kennel"},
                },
                "type": "object",
            },
            "Pedigree": {
                "properties": {
                    "name": {"description": "Registered pedigree name", "type": "string"},
                    "sire": {"$ref": "#/components/schemas/Pedigree"},
                },
                "type": "object",
            },
        },
    },
}

REGISTRY_SHA = "4e07408562bedb8b60ce05c1decfe3ad16b72230967de01f640b7e4729b49fce"
REGISTRY_NAME = "registry.json"
GET_MANIFEST = "registry.json#/paths/~1manifests/get"
MANIFEST_KIND = "/components/schemas/Manifest/properties/kind/description"
MANIFEST_OPERATION_ID = "/paths/~1manifests/get/operationId"

REGISTRY = {
    "openapi": "3.0.3",
    "info": {"title": "Breed Registry Service", "version": "2.2.0"},
    "paths": {
        "/manifests": {
            "get": {
                "operationId": "getManifest",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Manifest"}}},
                        "description": "The registry manifest",
                    },
                },
            },
        },
    },
    "components": {
        "schemas": {
            "Manifest": {
                "properties": {
                    "$ref": {"description": "Location the manifest points at, kept as written", "type": "string"},
                    "kind": {"description": "Resource kind", "type": "string"},
                },
                "type": "object",
            },
        },
    },
}

FAN_OUT_SHA = "b5bb9d8014a0f9b1d61e21e796d78dccdf1352f23cd32812f4850b878ae4944c"
FAN_OUT_NAME = "fanout.json"
FAN_OUT_TIERS = 22
LIST_TIERS = "fanout.json#/paths/~1tiers/get"
LIST_TIERS_OPERATION_ID = "/paths/~1tiers/get/operationId"

FAN_OUT = {
    "openapi": "3.0.3",
    "info": {"title": "Tier Fan-out Service", "version": "0.9.0"},
    "paths": {
        "/tiers": {
            "get": {
                "operationId": "listTiers",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Tier0"}}},
                        "description": "The tiers",
                    },
                },
            },
        },
    },
    "components": {
        "schemas": {
            **{
                f"Tier{tier}": {
                    "properties": {
                        "left": {"$ref": f"#/components/schemas/Tier{tier + 1}"},
                        "right": {"$ref": f"#/components/schemas/Tier{tier + 1}"},
                    },
                    "type": "object",
                }
                for tier in range(FAN_OUT_TIERS)
            },
            f"Tier{FAN_OUT_TIERS}": {"type": "string"},
        },
    },
}

CLUBS_SHA = "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
CLUBS_NAME = "clubs.json"
ENTER_SHOW = "clubs.json#/paths/~1shows/post"
GET_CURRENT_TAG = "clubs.json#/paths/~1tags~1current/get"
LIST_KENNEL_DOGS = "clubs.json#/paths/~1kennels~1{kennelId}~1dogs/get"
GET_SHOW_RESULTS = "clubs.json#/paths/~1results/get"

ENTRY_HISTORY = "/components/schemas/Entry/properties/history"
ENTRY_TAG = "/components/schemas/Entry/properties/tag"
CURRENT_TAG_SCHEMA = "/paths/~1tags~1current/get/responses/200/content/application~1json/schema"
OVERRIDDEN_KENNEL_ID = "/paths/~1kennels~1{kennelId}~1dogs/parameters/0/description"
COPIED_BREED = "/paths/~1kennels~1{kennelId}~1dogs/parameters/1/description"
COPIED_BREED_PARAMETER = "/paths/~1kennels~1{kennelId}~1dogs/parameters/1"
SHOW_RESULTS_SUMMARY = "/components/schemas/ShowResults/description"

RESULT_LEAVES = 40
PLACEMENT_TALLIES = {
    "properties": {f"a{index}": {"type": "integer"} for index in range(RESULT_LEAVES)},
    "type": "object",
}

# Eight properties deep: each leaf's flat-paths line carries every one of these names.
SHOW_RESULTS = {
    "description": "Results of the national championship show",
    "properties": {
        "nationalChampionshipRounds": {
            "properties": {
                "regionalQualifyingHeats": {
                    "properties": {
                        "breedGroupStandings": {
                            "properties": {
                                "judgingPanelAssessments": {
                                    "properties": {
                                        "conformationScoreSheets": {
                                            "properties": {
                                                "movementAndGaitRatings": {
                                                    "properties": {
                                                        "temperamentObservations": {
                                                            "properties": {"finalPlacementTallies": PLACEMENT_TALLIES},
                                                            "type": "object",
                                                        },
                                                    },
                                                    "type": "object",
                                                },
                                            },
                                            "type": "object",
                                        },
                                    },
                                    "type": "object",
                                },
                            },
                            "type": "object",
                        },
                    },
                    "type": "object",
                },
            },
            "type": "object",
        },
    },
    "type": "object",
}

CLUBS = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Club Service", "version": "4.0.0"},
    "paths": {
        "/shows": {
            "post": {
                "operationId": "enterShow",
                "requestBody": {
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Entry"}}},
                },
                "responses": {
                    "201": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Tag"}}},
                        "description": "Entered",
                    },
                },
            },
        },
        "/tags/current": {
            "get": {
                "operationId": "getCurrentTag",
                "responses": {
                    "200": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "$ref": "#/components/schemas/Tag",
                                    "description": "The ring tag issued at the show",
                                },
                            },
                        },
                        "description": "The current tag",
                    },
                },
            },
        },
        "/kennels/{kennelId}/dogs": {
            "parameters": [
                {
                    "description": "Kennel number as the path names it",
                    "in": "path",
                    "name": "kennelId",
                    "required": True,
                    "schema": {"type": "string"},
                },
                {
                    "description": "Breed filter shared by the path",
                    "in": "query",
                    "name": "breed",
                    "schema": {"type": "string"},
                },
            ],
            "get": {
                "operationId": "listKennelDogs",
                "parameters": [
                    {
                        "description": "Kennel number as the operation names it",
                        "in": "path",
                        "name": "kennelId",
                        "required": True,
                        "schema": {"type": "string"},
                    },
                ],
                "responses": {"200": {"description": "The kennel's dogs"}},
            },
        },
        "/results": {
            "get": {
                "operationId": "getShowResults",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ShowResults"}}},
                        "description": "The show results",
                    },
                },
            },
        },
    },
    "components": {
        "schemas": {
            "Entry": {
                "properties": {
                    "history": {"$ref": "#/components/schemas/Lineage"},
                    "tag": {"$ref": "#/components/schemas/Tag"},
                },
                "type": "object",
            },
            "Lineage": {"description": HELLO_1500, "type": "string"},
            "ShowResults": SHOW_RESULTS,
            "Tag": {
                "properties": {"ring": {"description": "Ring number worn at the show", "type": "string"}},
                "type": "object",
            },
        },
    },
}

ALIASES_SHA = "fd61a03af4f77d870fc21e05e7e80678095c92d808cfb3b5c279ee04c74aca13"
ALIASES_NAME = "aliases.json"
GET_REGISTRATION = "aliases.json#/paths/~1registrations/get"
REGISTRATION_SCHEMA = "/paths/~1registrations/get/responses/200/content/application~1json/schema"

ALIASES = {
    "openapi": "3.0.3",
    "info": {"title": "Pedigree Alias Service", "version": "1.0.0"},
    "paths": {
        "/registrations": {
            "get": {
                "operationId": "getRegistration",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/LineageAlias"}}},
                        "description": "The registration",
                    },
                },
            },
        },
    },
    "components": {
        "schemas": {
            "Lineage": {"description": HELLO_1500, "type": "string"},
            "LineageAlias": {"$ref": "#/components/schemas/Lineage"},
        },
    },
}


def build_graph(document, name, sha):
    """The unit graph the OpenAPI adapter builds from a copy of a hand document."""
    return OpenApiAdapter().build(copy.deepcopy(document), name, sha)


@pytest.fixture(scope="module")
def rescues_graph():
    """The rescues unit graph, shared by the tests that judge one field each."""
    return build_graph(RESCUES, RESCUES_NAME, RESCUES_SHA)


@pytest.fixture(scope="module")
def registry_graph():
    """The registry unit graph: getManifest, whose deref-control render is a library failure."""
    return build_graph(REGISTRY, REGISTRY_NAME, REGISTRY_SHA)


@pytest.fixture(scope="module")
def clubs_graph():
    """The clubs unit graph: enterShow, getCurrentTag, listKennelDogs and getShowResults."""
    return build_graph(CLUBS, CLUBS_NAME, CLUBS_SHA)


@pytest.fixture(scope="module")
def aliases_graph():
    """The aliases unit graph: getRegistration, whose response is a $ref to a $ref."""
    return build_graph(ALIASES, ALIASES_NAME, ALIASES_SHA)


def render_minified(graph, operation, policy):
    """The minified render of the operation under the policy, the serialisation the reachability share is judged
    on."""
    return render_operation(graph, operation, policy)[JUDGED]


@pytest.mark.parametrize("policy", STUB_MARKER_POLICIES)
def test_field_of_a_component_inlined_then_shown_as_seen_counts_as_visible(policy, rescues_graph):
    # adoptDog: Dog inlined in the request body, then a $seen marker in the 201 response.
    render = render_minified(rescues_graph, ADOPT_DOG, policy)
    assert is_field_visible(rescues_graph, ADOPT_DOG, render, DOG_MICROCHIP) is True


@pytest.mark.parametrize(
    ("operation", "pointer", "policy"),
    paired(
        [
            pytest.param(REGISTER_PEDIGREE, PEDIGREE_NAME, id="self-reference-marked-circular"),
            pytest.param(LIST_OWNERS, OWNER_FULL_NAME, id="two-component-cycle-back-to-its-start-marked-circular"),
            pytest.param(LIST_OWNERS, KENNEL_LICENCE, id="component-inside-the-cycle"),
        ],
        STUB_MARKER_POLICIES,
    ),
)
def test_field_of_a_component_inlined_then_shown_as_circular_counts_as_visible(
    policy, operation, pointer, rescues_graph
):
    render = render_minified(rescues_graph, operation, policy)
    assert is_field_visible(rescues_graph, operation, render, pointer) is True


def test_field_behind_an_omitted_marker_does_not_count_as_visible(rescues_graph):
    # budgeted-1k keeps getDogRecord's pass with DogRecord inlined and Lineage $omitted.
    render = render_minified(rescues_graph, GET_DOG_RECORD, "budgeted-1k")
    assert is_field_visible(rescues_graph, GET_DOG_RECORD, render, LINEAGE) is False


def test_field_inlined_above_an_omitted_marker_counts_as_visible(rescues_graph):
    render = render_minified(rescues_graph, GET_DOG_RECORD, "budgeted-1k")
    assert is_field_visible(rescues_graph, GET_DOG_RECORD, render, DOG_RECORD_NAME) is True


@pytest.mark.parametrize(
    ("operation", "policy", "pointer"),
    [
        pytest.param(LIST_DOGS, "pointers", DOG_MICROCHIP, id="pointers-leaves-the-ref-as-written"),
        pytest.param(
            GET_KENNEL_HISTORY, "budgeted-1k", DOG_MICROCHIP, id="render-over-its-budget-sent-whole-unexpanded"
        ),
        pytest.param(
            LIST_SHELTER_DOGS, "pointers", SHELTER_ID_DESCRIPTION, id="copied-path-level-parameter-ref-under-pointers"
        ),
    ],
)
def test_field_behind_an_unexpanded_ref_does_not_count_as_visible(operation, policy, pointer, rescues_graph):
    render = render_minified(rescues_graph, operation, policy)
    assert is_field_visible(rescues_graph, operation, render, pointer) is False


@pytest.mark.parametrize(
    ("policy", "visible"),
    [
        pytest.param("pointers", False, id="pointers-not-visible"),
        pytest.param("inline-stub", True, id="inline-stub-visible"),
    ],
)
def test_field_outside_paths_reached_through_a_ref_follows_the_policy(policy, visible, rescues_graph):
    # Requirement 41's example: a field under /components reached through a $ref from its gold operation.
    render = render_minified(rescues_graph, LIST_DOGS, policy)
    assert is_field_visible(rescues_graph, LIST_DOGS, render, DOG_MICROCHIP) is visible


@pytest.mark.parametrize(
    ("operation", "policy", "pointer"),
    [
        pytest.param(LIST_DOGS, "deref-control", DOG_MICROCHIP, id="deref-control-inlines-dog"),
        pytest.param(GET_DOG_RECORD, "budgeted-4k", LINEAGE, id="budgeted-4k-keeps-the-whole-expansion"),
        pytest.param(GET_DOG_RECORD, "budgeted-16k", LINEAGE, id="budgeted-16k-keeps-the-whole-expansion"),
        pytest.param(GET_KENNEL_HISTORY, "budgeted-4k", DOG_MICROCHIP, id="budgeted-4k-inlines-dog-past-1k"),
        pytest.param(LIST_SHELTER_DOGS, "inline-stub", SHELTER_ID_DESCRIPTION, id="inline-stub-expands-the-parameter"),
    ],
)
def test_field_behind_a_ref_counts_as_visible_once_the_policy_inlines_it(operation, policy, pointer, rescues_graph):
    render = render_minified(rescues_graph, operation, policy)
    assert is_field_visible(rescues_graph, operation, render, pointer) is True


@pytest.mark.parametrize(
    ("pointer", "policy"),
    paired(
        [
            pytest.param(ADOPTION_FEE, id="x-key"),
            pytest.param(ADOPTION_EXAMPLE_NAME, id="example-value"),
        ],
        POLICIES,
    ),
)
def test_field_in_the_operation_itself_counts_as_visible_under_every_policy(policy, pointer, rescues_graph):
    render = render_minified(rescues_graph, ADOPT_DOG, policy)
    assert is_field_visible(rescues_graph, ADOPT_DOG, render, pointer) is True


def test_field_of_an_operation_sent_whole_over_its_budget_counts_as_visible(rescues_graph):
    # getKennelHistory's own description is over 1,000 tokens: budgeted-1k sends its unexpanded render whole.
    render = render_minified(rescues_graph, GET_KENNEL_HISTORY, "budgeted-1k")
    assert is_field_visible(rescues_graph, GET_KENNEL_HISTORY, render, HISTORY_DESCRIPTION) is True


@pytest.mark.parametrize("policy", EXPANDING_POLICIES)
def test_copied_path_level_parameter_counts_as_visible_under_every_expanding_policy(policy, rescues_graph):
    # The parameter's own node is a $ref to ShelterId: requirement 68 counts it once the render expands it.
    render = render_minified(rescues_graph, LIST_SHELTER_DOGS, policy)
    assert is_field_visible(rescues_graph, LIST_SHELTER_DOGS, render, SHELTER_PARAMETER) is True


@pytest.mark.parametrize(
    ("policy", "pointer"),
    [
        pytest.param("inline-stub", LIST_DOGS_OPERATION_ID, id="field-of-another-operation"),
        pytest.param("inline-stub", OWNER_FULL_NAME, id="component-the-operation-never-reaches"),
        pytest.param("inline-stub", DOG_LICENCE_NUMBER, id="inline-stub-component-whose-name-extends-an-inlined-one"),
        pytest.param(
            "deref-control", DOG_LICENCE_NUMBER, id="deref-control-component-whose-name-extends-an-inlined-one"
        ),
    ],
)
def test_field_outside_the_render_of_its_operation_does_not_count_as_visible(policy, pointer, rescues_graph):
    # Judged in adoptDog's render, which inlines Dog and nothing else.
    render = render_minified(rescues_graph, ADOPT_DOG, policy)
    assert is_field_visible(rescues_graph, ADOPT_DOG, render, pointer) is False


@pytest.mark.parametrize(
    "pointer",
    [
        pytest.param(MANIFEST_KIND, id="field-of-a-component"),
        pytest.param(MANIFEST_OPERATION_ID, id="field-of-the-operation-itself"),
    ],
)
def test_render_with_no_text_shows_no_field(pointer, registry_graph):
    # getManifest's deref-control render is a library failure: it has no text.
    render = render_minified(registry_graph, GET_MANIFEST, "deref-control")
    assert is_field_visible(registry_graph, GET_MANIFEST, render, pointer) is False


@pytest.mark.parametrize("policy", STUB_MARKER_POLICIES)
def test_other_policies_show_the_field_of_an_operation_deref_control_fails_on(policy, registry_graph):
    render = render_minified(registry_graph, GET_MANIFEST, policy)
    assert is_field_visible(registry_graph, GET_MANIFEST, render, MANIFEST_KIND) is True


# Requirement 68: a gold field whose own node is a $ref.


@pytest.mark.parametrize(
    ("operation", "policy", "pointer"),
    [
        pytest.param(LIST_DOGS, "pointers", LIST_DOGS_SCHEMA, id="operation-schema-ref-left-as-written-by-pointers"),
        pytest.param(
            GET_KENNEL_HISTORY, "budgeted-1k", HISTORY_SCHEMA, id="operation-schema-ref-no-pass-expands-sent-whole"
        ),
        pytest.param(
            LIST_SHELTER_DOGS, "pointers", SHELTER_PARAMETER, id="path-level-parameter-given-as-a-ref-under-pointers"
        ),
    ],
)
def test_field_whose_node_is_a_bare_ref_does_not_count_as_visible(operation, policy, pointer, rescues_graph):
    render = render_minified(rescues_graph, operation, policy)
    assert is_field_visible(rescues_graph, operation, render, pointer) is False


@pytest.mark.parametrize(
    ("operation", "policy", "pointer"),
    [
        pytest.param(LIST_DOGS, "inline-stub", LIST_DOGS_SCHEMA, id="inline-stub-expands-the-operation-schema-ref"),
        pytest.param(LIST_DOGS, "deref-control", LIST_DOGS_SCHEMA, id="deref-control-expands-the-operation-schema-ref"),
        pytest.param(
            GET_KENNEL_HISTORY, "budgeted-4k", HISTORY_SCHEMA, id="budgeted-4k-expands-the-ref-budgeted-1k-leaves"
        ),
    ],
)
def test_field_whose_node_is_a_ref_counts_as_visible_once_the_render_expands_it(
    operation, policy, pointer, rescues_graph
):
    render = render_minified(rescues_graph, operation, policy)
    assert is_field_visible(rescues_graph, operation, render, pointer) is True


def test_field_whose_node_is_a_ref_cut_as_omitted_does_not_count_as_visible(clubs_graph):
    # Requirement 68's IngressClassSpec example: budgeted-1k keeps enterShow's pass with Entry inlined and its history
    # shown as {"$omitted": ...}; Lineage is inlined nowhere else in that render.
    render = render_minified(clubs_graph, ENTER_SHOW, "budgeted-1k")
    assert is_field_visible(clubs_graph, ENTER_SHOW, render, ENTRY_HISTORY) is False


def test_field_whose_node_is_a_ref_cut_as_omitted_counts_as_visible_when_its_target_is_inlined_elsewhere(clubs_graph):
    # The same kept pass cuts Entry's tag as $omitted and inlines Tag in the 201 response.
    render = render_minified(clubs_graph, ENTER_SHOW, "budgeted-1k")
    assert is_field_visible(clubs_graph, ENTER_SHOW, render, ENTRY_TAG) is True


@pytest.mark.parametrize(
    "pointer",
    [
        pytest.param(ENTRY_HISTORY, id="history-ref-to-lineage"),
        pytest.param(ENTRY_TAG, id="tag-ref-to-tag"),
    ],
)
def test_field_whose_node_is_a_ref_counts_as_visible_when_a_larger_budget_expands_it(pointer, clubs_graph):
    # budgeted-4k keeps enterShow's whole expansion: Lineage and Tag are inlined under Entry.
    render = render_minified(clubs_graph, ENTER_SHOW, "budgeted-4k")
    assert is_field_visible(clubs_graph, ENTER_SHOW, render, pointer) is True


@pytest.mark.parametrize(
    ("policy", "visible"),
    [
        pytest.param("pointers", False, id="pointers-leaves-the-chain-unexpanded"),
        pytest.param("budgeted-1k", False, id="budgeted-1k-does-not-inline-the-chain-to-its-end"),
        pytest.param("budgeted-4k", True, id="budgeted-4k-inlines-the-whole-chain"),
        pytest.param("inline-stub", True, id="inline-stub-inlines-the-whole-chain"),
    ],
)
def test_field_whose_node_is_a_ref_to_a_ref_counts_only_when_the_whole_chain_is_inlined(policy, visible, aliases_graph):
    render = render_minified(aliases_graph, GET_REGISTRATION, policy)
    assert is_field_visible(aliases_graph, GET_REGISTRATION, render, REGISTRATION_SCHEMA) is visible


@pytest.mark.parametrize(
    ("policy", "visible"),
    [
        pytest.param("pointers", False, id="pointers-shows-only-the-description-beside-the-ref"),
        pytest.param("inline-stub", True, id="inline-stub-inlines-the-target"),
    ],
)
def test_field_whose_ref_has_a_description_beside_it_counts_only_when_its_target_is_inlined(
    policy, visible, clubs_graph
):
    render = render_minified(clubs_graph, GET_CURRENT_TAG, policy)
    assert is_field_visible(clubs_graph, GET_CURRENT_TAG, render, CURRENT_TAG_SCHEMA) is visible


@pytest.mark.parametrize("policy", POLICIES)
def test_path_level_parameter_the_operation_overrides_does_not_count_as_visible(policy, clubs_graph):
    render = render_minified(clubs_graph, LIST_KENNEL_DOGS, policy)
    assert is_field_visible(clubs_graph, LIST_KENNEL_DOGS, render, OVERRIDDEN_KENNEL_ID) is False


@pytest.mark.parametrize("policy", POLICIES)
def test_path_level_parameter_the_operation_does_not_override_counts_as_visible_under_every_policy(policy, clubs_graph):
    render = render_minified(clubs_graph, LIST_KENNEL_DOGS, policy)
    assert is_field_visible(clubs_graph, LIST_KENNEL_DOGS, render, COPIED_BREED) is True


def test_copied_parameter_pointers_leave_out_the_path_level_parameter_the_operation_overrides(clubs_graph):
    unit = find_operation(clubs_graph, LIST_KENNEL_DOGS)
    assert copied_parameter_pointers(unit) == [COPIED_BREED_PARAMETER]


# Requirement 69: each serialisation's render is judged.


@pytest.mark.parametrize(
    ("serialisation", "visible"),
    [
        pytest.param("minified", True, id="minified-keeps-the-pass-with-show-results-inlined"),
        pytest.param("flat-paths", False, id="flat-paths-keeps-the-unexpanded-pass"),
    ],
)
def test_budgeted_policy_judges_the_field_on_the_pass_each_serialisation_keeps(serialisation, visible, clubs_graph):
    render = render_operation(clubs_graph, GET_SHOW_RESULTS, "budgeted-1k")[serialisation]
    assert is_field_visible(clubs_graph, GET_SHOW_RESULTS, render, SHOW_RESULTS_SUMMARY) is visible


@pytest.mark.parametrize(
    ("policy", "visible", "serialisation"),
    paired(
        [
            pytest.param("deref-control", True, id="deref-control"),
            pytest.param("pointers", False, id="pointers"),
            pytest.param("inline-stub", True, id="inline-stub"),
        ],
        SIX,
    ),
)
def test_unbudgeted_policy_judges_the_field_alike_in_every_serialisation(policy, visible, serialisation, clubs_graph):
    render = render_operation(clubs_graph, GET_SHOW_RESULTS, policy)[serialisation]
    assert is_field_visible(clubs_graph, GET_SHOW_RESULTS, render, SHOW_RESULTS_SUMMARY) is visible


LINEAGE_TARGET = FieldTarget(query="q-field-lineage", operation=GET_DOG_RECORD, pointer=LINEAGE)
MANIFEST_TARGET = FieldTarget(query="q-field-manifest-kind", operation=GET_MANIFEST, pointer=MANIFEST_KIND)
TIERS_TARGET = FieldTarget(query="q-field-tiers", operation=LIST_TIERS, pointer=LIST_TIERS_OPERATION_ID)
DOG_TARGET = FieldTarget(query="q-field-dog-microchip", operation=LIST_DOGS, pointer=DOG_MICROCHIP)
SHOW_TARGET = FieldTarget(query="q-field-show-results", operation=GET_SHOW_RESULTS, pointer=SHOW_RESULTS_SUMMARY)


def build_results(workload, document, query, pointer, outcomes):
    """The FieldResults expected for one gold field, from (policy, render, is_visible) triples written out, each the
    same in all six serialisations (none of these renders differs by serialisation)."""
    return sorted(
        FieldResult(
            workload=workload,
            document=document,
            query=query,
            pointer=pointer,
            policy=policy,
            serialisation=serialisation,
            render=render,
            is_visible=is_visible,
        )
        for policy, render, is_visible in outcomes
        for serialisation in SIX
    )


def expand_rows(workload, document, pointer, outcomes):
    """The field-table rows expected for one gold field, from (policy, render, visibility) triples written out, each
    the same in all six serialisations."""
    return sorted(
        (workload, document, pointer, policy, serialisation, render, visibility)
        for policy, render, visibility in outcomes
        for serialisation in SIX
    )


def measure_and_judge(measurements, workload, document, target):
    """Measure the target's gold operation for the tables, keeping its renders for the gold field, then judge the
    field in them."""
    reported = []
    measurements.measure(
        workload, document.name, document.graph, target.operation, reported.append, has_gold_field=True
    )
    measurements.judge_field(workload, document, target, reported.append)


@pytest.fixture(scope="module")
def judged_fields(model_counter):
    """Measurements after judging three W-GURU gold fields and one W-BIG gold field, each in its own document."""
    measurements = Measurements(model_counter)
    rescues = build_graph(RESCUES, RESCUES_NAME, RESCUES_SHA)
    registry = build_graph(REGISTRY, REGISTRY_NAME, REGISTRY_SHA)
    fan_out = build_graph(FAN_OUT, FAN_OUT_NAME, FAN_OUT_SHA)
    judged = [
        ("w-guru", Document(RESCUES_NAME, rescues, [GET_DOG_RECORD], [LINEAGE_TARGET], []), LINEAGE_TARGET),
        ("w-guru", Document(REGISTRY_NAME, registry, [GET_MANIFEST], [MANIFEST_TARGET], []), MANIFEST_TARGET),
        ("w-guru", Document(FAN_OUT_NAME, fan_out, [LIST_TIERS], [TIERS_TARGET], []), TIERS_TARGET),
        ("w-big", Document(RESCUES_NAME, rescues, [LIST_DOGS], [DOG_TARGET], []), DOG_TARGET),
    ]
    for workload, document, target in judged:
        measure_and_judge(measurements, workload, document, target)
    return measurements


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param(
            "q-field-lineage",
            build_results(
                "w-guru",
                "rescues.json",
                "q-field-lineage",
                LINEAGE,
                [
                    ("deref-control", "rendered", True),
                    ("pointers", "rendered", False),
                    ("inline-stub", "rendered", True),
                    ("budgeted-1k", "rendered", False),
                    ("budgeted-4k", "rendered", True),
                    ("budgeted-16k", "rendered", True),
                ],
            ),
            id="lineage-cut-under-budgeted-1k",
        ),
        pytest.param(
            "q-field-manifest-kind",
            build_results(
                "w-guru",
                "registry.json",
                "q-field-manifest-kind",
                MANIFEST_KIND,
                [
                    ("deref-control", "library failure", False),
                    ("pointers", "rendered", False),
                    ("inline-stub", "rendered", True),
                    ("budgeted-1k", "rendered", True),
                    ("budgeted-4k", "rendered", True),
                    ("budgeted-16k", "rendered", True),
                ],
            ),
            id="manifest-deref-control-library-failure",
        ),
        pytest.param(
            "q-field-tiers",
            build_results(
                "w-guru",
                "fanout.json",
                "q-field-tiers",
                LIST_TIERS_OPERATION_ID,
                [
                    ("deref-control", "over the node cap", False),
                    ("pointers", "rendered", True),
                    ("inline-stub", "rendered", True),
                    ("budgeted-1k", "rendered", True),
                    ("budgeted-4k", "rendered", True),
                    ("budgeted-16k", "rendered", True),
                ],
            ),
            id="tiers-deref-control-over-the-node-cap",
        ),
        pytest.param(
            "q-field-dog-microchip",
            build_results(
                "w-big",
                "rescues.json",
                "q-field-dog-microchip",
                DOG_MICROCHIP,
                [
                    ("deref-control", "rendered", True),
                    ("pointers", "rendered", False),
                    ("inline-stub", "rendered", True),
                    ("budgeted-1k", "rendered", True),
                    ("budgeted-4k", "rendered", True),
                    ("budgeted-16k", "rendered", True),
                ],
            ),
            id="w-big-dog-behind-a-ref",
        ),
    ],
)
def test_judge_field_gives_one_result_per_policy_and_serialisation_for_its_gold_pointer(query, expected, judged_fields):
    assert sorted(result for result in judged_fields.fields if result.query == query) == expected


def test_judge_field_refuses_an_operation_not_measured_for_its_gold_field(model_counter):
    # Requirement 69: the field is judged from the renders the tables already made, with no second render.
    measurements = Measurements(model_counter)
    reported = []
    rescues = build_graph(RESCUES, RESCUES_NAME, RESCUES_SHA)
    measurements.measure("w-guru", RESCUES_NAME, rescues, LIST_DOGS, reported.append)
    document = Document(RESCUES_NAME, rescues, [LIST_DOGS], [DOG_TARGET], [])
    with pytest.raises(KeyError):
        measurements.judge_field("w-guru", document, DOG_TARGET, reported.append)
    assert measurements.fields == []


@pytest.fixture(scope="module")
def field_table(judged_fields, read_table):
    """The stage_2a_fields table of the four judged gold fields: its header and records."""
    return read_table(judged_fields.field_table())


@pytest.fixture(scope="module")
def reachability_table(judged_fields, read_table):
    """The stage_2a_reachability table of the four judged gold fields: its header and records."""
    return read_table(judged_fields.reachability_table())


def test_field_table_header_names_the_result_fields(field_table):
    header, _ = field_table
    assert header == ["workload", "document", "query", "pointer", "policy", "serialisation", "render", "visibility"]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param(
            "q-field-lineage",
            expand_rows(
                "w-guru",
                "rescues.json",
                LINEAGE,
                [
                    ("budgeted-16k", "rendered", "visible"),
                    ("budgeted-1k", "rendered", "not-visible"),
                    ("budgeted-4k", "rendered", "visible"),
                    ("deref-control", "rendered", "visible"),
                    ("inline-stub", "rendered", "visible"),
                    ("pointers", "rendered", "not-visible"),
                ],
            ),
            id="lineage-cut-under-budgeted-1k",
        ),
        pytest.param(
            "q-field-manifest-kind",
            expand_rows(
                "w-guru",
                "registry.json",
                MANIFEST_KIND,
                [
                    ("budgeted-16k", "rendered", "visible"),
                    ("budgeted-1k", "rendered", "visible"),
                    ("budgeted-4k", "rendered", "visible"),
                    ("deref-control", "library failure", "not-visible"),
                    ("inline-stub", "rendered", "visible"),
                    ("pointers", "rendered", "not-visible"),
                ],
            ),
            id="manifest-deref-control-library-failure",
        ),
        pytest.param(
            "q-field-tiers",
            expand_rows(
                "w-guru",
                "fanout.json",
                LIST_TIERS_OPERATION_ID,
                [
                    ("budgeted-16k", "rendered", "visible"),
                    ("budgeted-1k", "rendered", "visible"),
                    ("budgeted-4k", "rendered", "visible"),
                    ("deref-control", "over the node cap", "not-visible"),
                    ("inline-stub", "rendered", "visible"),
                    ("pointers", "rendered", "visible"),
                ],
            ),
            id="tiers-deref-control-over-the-node-cap",
        ),
        pytest.param(
            "q-field-dog-microchip",
            expand_rows(
                "w-big",
                "rescues.json",
                DOG_MICROCHIP,
                [
                    ("budgeted-16k", "rendered", "visible"),
                    ("budgeted-1k", "rendered", "visible"),
                    ("budgeted-4k", "rendered", "visible"),
                    ("deref-control", "rendered", "visible"),
                    ("inline-stub", "rendered", "visible"),
                    ("pointers", "rendered", "not-visible"),
                ],
            ),
            id="w-big-dog-behind-a-ref",
        ),
    ],
)
def test_field_table_holds_one_row_per_policy_and_serialisation_for_each_gold_pointer(query, expected, field_table):
    _, records = field_table
    assert (
        sorted(
            (
                record["workload"],
                record["document"],
                record["pointer"],
                record["policy"],
                record["serialisation"],
                record["render"],
                record["visibility"],
            )
            for record in records
            if record["query"] == query
        )
        == expected
    )


def test_reachability_table_header_names_the_cell_the_counts_the_share_and_the_renders_with_no_text(
    reachability_table,
):
    header, _ = reachability_table
    assert header == ["workload", "policy", "pointers", "visible", "visible_share", "no_text", "over_the_line"]


def test_reachability_table_counts_visible_pointers_per_workload_and_policy(reachability_table):
    # W-GURU judged three pointers (Lineage, Manifest kind, listTiers' operationId), W-BIG one (Dog's microchip
    # code), each counted once, on its minified render. Under deref-control Manifest's library failure and listTiers'
    # over-cap render have no text: they are left out of `pointers` and counted in `no_text`.
    _, records = reachability_table
    assert {
        (record["workload"], record["policy"]): (
            float(record["pointers"]),
            float(record["visible"]),
            float(record["no_text"]),
        )
        for record in records
    } == {
        ("w-big", "deref-control"): (1.0, 1.0, 0.0),
        ("w-big", "pointers"): (1.0, 0.0, 0.0),
        ("w-big", "inline-stub"): (1.0, 1.0, 0.0),
        ("w-big", "budgeted-1k"): (1.0, 1.0, 0.0),
        ("w-big", "budgeted-4k"): (1.0, 1.0, 0.0),
        ("w-big", "budgeted-16k"): (1.0, 1.0, 0.0),
        ("w-guru", "deref-control"): (1.0, 1.0, 2.0),
        ("w-guru", "pointers"): (3.0, 1.0, 0.0),
        ("w-guru", "inline-stub"): (3.0, 3.0, 0.0),
        ("w-guru", "budgeted-1k"): (3.0, 2.0, 0.0),
        ("w-guru", "budgeted-4k"): (3.0, 3.0, 0.0),
        ("w-guru", "budgeted-16k"): (3.0, 3.0, 0.0),
    }


def test_reachability_table_writes_the_visible_share_with_four_decimals(reachability_table):
    _, records = reachability_table
    assert {(record["workload"], record["policy"]): record["visible_share"] for record in records} == {
        ("w-big", "deref-control"): "1.0000",
        ("w-big", "pointers"): "0.0000",
        ("w-big", "inline-stub"): "1.0000",
        ("w-big", "budgeted-1k"): "1.0000",
        ("w-big", "budgeted-4k"): "1.0000",
        ("w-big", "budgeted-16k"): "1.0000",
        ("w-guru", "deref-control"): "1.0000",
        ("w-guru", "pointers"): "0.3333",
        ("w-guru", "inline-stub"): "1.0000",
        ("w-guru", "budgeted-1k"): "0.6667",
        ("w-guru", "budgeted-4k"): "1.0000",
        ("w-guru", "budgeted-16k"): "1.0000",
    }


def test_reachability_table_rows_are_sorted_by_workload(reachability_table):
    # Sorted by workload then policy; the policy order within a workload is not stated beyond "sorted", so only the
    # workload order is asserted.
    _, records = reachability_table
    assert [record["workload"] for record in records] == ["w-big"] * 6 + ["w-guru"] * 6


@pytest.fixture(scope="module")
def w_guru_only_reachability(model_counter, read_table):
    """The stage_2a_reachability table after one W-GURU gold field was judged and no W-BIG one."""
    measurements = Measurements(model_counter)
    rescues = build_graph(RESCUES, RESCUES_NAME, RESCUES_SHA)
    measure_and_judge(
        measurements, "w-guru", Document(RESCUES_NAME, rescues, [LIST_DOGS], [DOG_TARGET], []), DOG_TARGET
    )
    return read_table(measurements.reachability_table())


def test_reachability_table_has_no_row_for_a_workload_with_no_judged_pointer(w_guru_only_reachability):
    _, records = w_guru_only_reachability
    assert sorted((record["workload"], record["policy"]) for record in records) == sorted(
        ("w-guru", policy) for policy in POLICIES
    )


@pytest.fixture(scope="module")
def share_measurements(model_counter):
    """Measurements after judging getShowResults' gold field for W-GURU, whose budgeted-1k pass differs by
    serialisation, and getManifest's for W-BIG, whose deref-control render is its one render with no text."""
    measurements = Measurements(model_counter)
    clubs = build_graph(CLUBS, CLUBS_NAME, CLUBS_SHA)
    registry = build_graph(REGISTRY, REGISTRY_NAME, REGISTRY_SHA)
    measure_and_judge(
        measurements, "w-guru", Document(CLUBS_NAME, clubs, [GET_SHOW_RESULTS], [SHOW_TARGET], []), SHOW_TARGET
    )
    measure_and_judge(
        measurements,
        "w-big",
        Document(REGISTRY_NAME, registry, [GET_MANIFEST], [MANIFEST_TARGET], []),
        MANIFEST_TARGET,
    )
    return measurements


@pytest.fixture(scope="module")
def share_fields(share_measurements, read_table):
    """The stage_2a_fields table of share_measurements: its header and records."""
    return read_table(share_measurements.field_table())


@pytest.fixture(scope="module")
def share_reachability(share_measurements, read_table):
    """The stage_2a_reachability table of share_measurements: its header and records."""
    return read_table(share_measurements.reachability_table())


def test_field_table_judges_a_budgeted_policy_on_each_serialisation_s_own_kept_pass(share_fields):
    _, records = share_fields
    assert {
        record["serialisation"]: record["visibility"]
        for record in records
        if record["query"] == "q-field-show-results"
        and record["policy"] == "budgeted-1k"
        and record["serialisation"] in ("minified", "flat-paths")
    } == {"flat-paths": "not-visible", "minified": "visible"}


def test_reachability_share_is_judged_on_the_minified_render(share_reachability):
    # Minified shows ShowResults under budgeted-1k and flat-paths does not: the share counts the one minified render.
    _, records = share_reachability
    assert [
        (float(record["pointers"]), float(record["visible"]), record["visible_share"])
        for record in records
        if (record["workload"], record["policy"]) == ("w-guru", "budgeted-1k")
    ] == [(1.0, 1.0, "1.0000")]


def test_reachability_table_leaves_a_render_with_no_text_out_of_the_share(share_reachability):
    # getManifest's deref-control render is a library failure, W-BIG's only pointer under that policy.
    _, records = share_reachability
    assert [
        (float(record["pointers"]), float(record["visible"]), record["visible_share"], float(record["no_text"]))
        for record in records
        if (record["workload"], record["policy"]) == ("w-big", "deref-control")
    ] == [(0.0, 0.0, "", 1.0)]
