"""Stage 2a field reachability: whether a gold field's content is visible in the render of its gold operation
(.spec/p2-assembly-card.md, Behaviour 9; Addendum 1, requirement 41; Failure and edge behaviour 31 and 55; ticket #59
criteria 1 to 3).

A gold field pointer is a plain RFC 6901 pointer into its document, as a query's gold_pointer is. It is judged in the
render of its own gold operation under each reference policy, never in another render or in the whole document. A
field in the operation itself or in its copied path-level parameters is visible; one under a component the render
inlined is visible, and stays visible when the component is later shown as `$seen` or `$circular`; one behind
`$omitted` or an unexpanded `$ref` is not. A render with no text (over the node cap, or a library failure) shows
nothing. The budgets are the three budgeted policies, so one result per policy is one per policy and budget. The
renders judged here are the minified ones, the serialisation Measurements.judge_field judges.

The hand documents are built through the real OpenAPI adapter, as tests/p2_assembly/test_reference_policy_renders.py
builds its own:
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

The stage_2a_fields table has one row per result, its visibility written "visible" or "not-visible". The
stage_2a_reachability table has one row per (workload, policy) with at least one judged pointer, sorted by workload
then policy, its share a decimal with four decimals.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import is_field_visible, render_operation
from p2_assembly.stage_2a import Document, FieldResult, FieldTarget, Measurements

POLICIES = ["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
STUB_MARKER_POLICIES = ["inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
DEREF_FAILURE_OTHER_EXPANDING_POLICIES = ["inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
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
KENNEL_HISTORY_DESCRIPTION = "/paths/~1kennels~1history/get/description"
SHELTER_PARAMETER = "/paths/~1shelters~1{shelterId}~1dogs/parameters/0"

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


def judged_render(graph, operation, policy):
    """The render of the operation under the policy that field reachability judges: the minified one."""
    return render_operation(graph, operation, policy)[JUDGED]


@pytest.mark.parametrize("policy", STUB_MARKER_POLICIES)
def test_field_of_a_component_inlined_then_shown_as_seen_counts_as_visible(policy, rescues_graph):
    # adoptDog: Dog inlined in the request body, then a $seen marker in the 201 response.
    render = judged_render(rescues_graph, ADOPT_DOG, policy)
    assert is_field_visible(rescues_graph, ADOPT_DOG, render, DOG_MICROCHIP) is True


@pytest.mark.parametrize(
    ("operation", "pointer"),
    [
        pytest.param(REGISTER_PEDIGREE, PEDIGREE_NAME, id="self-reference-marked-circular"),
        pytest.param(LIST_OWNERS, OWNER_FULL_NAME, id="two-component-cycle-back-to-its-start-marked-circular"),
        pytest.param(LIST_OWNERS, KENNEL_LICENCE, id="component-inside-the-cycle"),
    ],
)
@pytest.mark.parametrize("policy", STUB_MARKER_POLICIES)
def test_field_of_a_component_inlined_then_shown_as_circular_counts_as_visible(
    policy, operation, pointer, rescues_graph
):
    render = judged_render(rescues_graph, operation, policy)
    assert is_field_visible(rescues_graph, operation, render, pointer) is True


def test_field_behind_an_omitted_marker_does_not_count_as_visible(rescues_graph):
    # budgeted-1k keeps getDogRecord's pass with DogRecord inlined and Lineage $omitted.
    render = judged_render(rescues_graph, GET_DOG_RECORD, "budgeted-1k")
    assert is_field_visible(rescues_graph, GET_DOG_RECORD, render, LINEAGE) is False


def test_field_inlined_above_an_omitted_marker_counts_as_visible(rescues_graph):
    render = judged_render(rescues_graph, GET_DOG_RECORD, "budgeted-1k")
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
    render = judged_render(rescues_graph, operation, policy)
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
    render = judged_render(rescues_graph, LIST_DOGS, policy)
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
    render = judged_render(rescues_graph, operation, policy)
    assert is_field_visible(rescues_graph, operation, render, pointer) is True


@pytest.mark.parametrize(
    "pointer",
    [
        pytest.param(ADOPTION_FEE, id="x-key"),
        pytest.param(ADOPTION_EXAMPLE_NAME, id="example-value"),
    ],
)
@pytest.mark.parametrize("policy", POLICIES)
def test_field_in_the_operation_itself_counts_as_visible_under_every_policy(policy, pointer, rescues_graph):
    render = judged_render(rescues_graph, ADOPT_DOG, policy)
    assert is_field_visible(rescues_graph, ADOPT_DOG, render, pointer) is True


def test_field_of_an_operation_sent_whole_over_its_budget_counts_as_visible(rescues_graph):
    # getKennelHistory's own description is over 1,000 tokens: budgeted-1k sends its unexpanded render whole.
    render = judged_render(rescues_graph, GET_KENNEL_HISTORY, "budgeted-1k")
    assert is_field_visible(rescues_graph, GET_KENNEL_HISTORY, render, KENNEL_HISTORY_DESCRIPTION) is True


@pytest.mark.parametrize("policy", POLICIES)
def test_copied_path_level_parameter_counts_as_visible_under_every_policy(policy, rescues_graph):
    render = judged_render(rescues_graph, LIST_SHELTER_DOGS, policy)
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
    render = judged_render(rescues_graph, ADOPT_DOG, policy)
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
    render = judged_render(registry_graph, GET_MANIFEST, "deref-control")
    assert is_field_visible(registry_graph, GET_MANIFEST, render, pointer) is False


@pytest.mark.parametrize("policy", DEREF_FAILURE_OTHER_EXPANDING_POLICIES)
def test_other_policies_show_the_field_of_an_operation_deref_control_fails_on(policy, registry_graph):
    render = judged_render(registry_graph, GET_MANIFEST, policy)
    assert is_field_visible(registry_graph, GET_MANIFEST, render, MANIFEST_KIND) is True


LINEAGE_TARGET = FieldTarget(query="q-field-lineage", operation=GET_DOG_RECORD, pointer=LINEAGE)
MANIFEST_TARGET = FieldTarget(query="q-field-manifest-kind", operation=GET_MANIFEST, pointer=MANIFEST_KIND)
TIERS_TARGET = FieldTarget(query="q-field-tiers", operation=LIST_TIERS, pointer=LIST_TIERS_OPERATION_ID)
DOG_TARGET = FieldTarget(query="q-field-dog-microchip", operation=LIST_DOGS, pointer=DOG_MICROCHIP)


def results(workload, document, query, pointer, outcomes):
    """The FieldResults expected for one gold field, from (policy, render, is_visible) triples written out."""
    return sorted(
        FieldResult(
            workload=workload,
            document=document,
            query=query,
            pointer=pointer,
            policy=policy,
            render=render,
            is_visible=is_visible,
        )
        for policy, render, is_visible in outcomes
    )


@pytest.fixture(scope="module")
def judged_fields(model_counter):
    """Measurements after judging three W-GURU gold fields and one W-BIG gold field, each in its own document."""
    measurements = Measurements(model_counter)
    reported = []
    rescues = build_graph(RESCUES, RESCUES_NAME, RESCUES_SHA)
    registry = build_graph(REGISTRY, REGISTRY_NAME, REGISTRY_SHA)
    fan_out = build_graph(FAN_OUT, FAN_OUT_NAME, FAN_OUT_SHA)
    judged = [
        ("w-guru", Document(RESCUES_NAME, rescues, [GET_DOG_RECORD], [LINEAGE_TARGET]), LINEAGE_TARGET),
        ("w-guru", Document(REGISTRY_NAME, registry, [GET_MANIFEST], [MANIFEST_TARGET]), MANIFEST_TARGET),
        ("w-guru", Document(FAN_OUT_NAME, fan_out, [LIST_TIERS], [TIERS_TARGET]), TIERS_TARGET),
        ("w-big", Document(RESCUES_NAME, rescues, [LIST_DOGS], [DOG_TARGET]), DOG_TARGET),
    ]
    for workload, document, target in judged:
        measurements.judge_field(workload, document, target, reported.append)
    return measurements


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param(
            "q-field-lineage",
            results(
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
            results(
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
            results(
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
            results(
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
def test_judge_field_gives_one_result_per_policy_for_its_gold_pointer(query, expected, judged_fields):
    assert sorted(result for result in judged_fields.fields if result.query == query) == expected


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
    assert header == ["workload", "document", "query", "pointer", "policy", "render", "visibility"]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param(
            "q-field-lineage",
            [
                ("w-guru", "rescues.json", LINEAGE, "budgeted-16k", "rendered", "visible"),
                ("w-guru", "rescues.json", LINEAGE, "budgeted-1k", "rendered", "not-visible"),
                ("w-guru", "rescues.json", LINEAGE, "budgeted-4k", "rendered", "visible"),
                ("w-guru", "rescues.json", LINEAGE, "deref-control", "rendered", "visible"),
                ("w-guru", "rescues.json", LINEAGE, "inline-stub", "rendered", "visible"),
                ("w-guru", "rescues.json", LINEAGE, "pointers", "rendered", "not-visible"),
            ],
            id="lineage-cut-under-budgeted-1k",
        ),
        pytest.param(
            "q-field-manifest-kind",
            [
                ("w-guru", "registry.json", MANIFEST_KIND, "budgeted-16k", "rendered", "visible"),
                ("w-guru", "registry.json", MANIFEST_KIND, "budgeted-1k", "rendered", "visible"),
                ("w-guru", "registry.json", MANIFEST_KIND, "budgeted-4k", "rendered", "visible"),
                ("w-guru", "registry.json", MANIFEST_KIND, "deref-control", "library failure", "not-visible"),
                ("w-guru", "registry.json", MANIFEST_KIND, "inline-stub", "rendered", "visible"),
                ("w-guru", "registry.json", MANIFEST_KIND, "pointers", "rendered", "not-visible"),
            ],
            id="manifest-deref-control-library-failure",
        ),
        pytest.param(
            "q-field-tiers",
            [
                ("w-guru", "fanout.json", LIST_TIERS_OPERATION_ID, "budgeted-16k", "rendered", "visible"),
                ("w-guru", "fanout.json", LIST_TIERS_OPERATION_ID, "budgeted-1k", "rendered", "visible"),
                ("w-guru", "fanout.json", LIST_TIERS_OPERATION_ID, "budgeted-4k", "rendered", "visible"),
                ("w-guru", "fanout.json", LIST_TIERS_OPERATION_ID, "deref-control", "over the node cap", "not-visible"),
                ("w-guru", "fanout.json", LIST_TIERS_OPERATION_ID, "inline-stub", "rendered", "visible"),
                ("w-guru", "fanout.json", LIST_TIERS_OPERATION_ID, "pointers", "rendered", "visible"),
            ],
            id="tiers-deref-control-over-the-node-cap",
        ),
        pytest.param(
            "q-field-dog-microchip",
            [
                ("w-big", "rescues.json", DOG_MICROCHIP, "budgeted-16k", "rendered", "visible"),
                ("w-big", "rescues.json", DOG_MICROCHIP, "budgeted-1k", "rendered", "visible"),
                ("w-big", "rescues.json", DOG_MICROCHIP, "budgeted-4k", "rendered", "visible"),
                ("w-big", "rescues.json", DOG_MICROCHIP, "deref-control", "rendered", "visible"),
                ("w-big", "rescues.json", DOG_MICROCHIP, "inline-stub", "rendered", "visible"),
                ("w-big", "rescues.json", DOG_MICROCHIP, "pointers", "rendered", "not-visible"),
            ],
            id="w-big-dog-behind-a-ref",
        ),
    ],
)
def test_field_table_holds_one_row_per_policy_for_each_gold_pointer(query, expected, field_table):
    _, records = field_table
    assert (
        sorted(
            (
                record["workload"],
                record["document"],
                record["pointer"],
                record["policy"],
                record["render"],
                record["visibility"],
            )
            for record in records
            if record["query"] == query
        )
        == expected
    )


def test_reachability_table_header_names_the_cell_the_counts_and_the_share(reachability_table):
    header, _ = reachability_table
    assert header == ["workload", "policy", "pointers", "visible", "visible_share"]


def test_reachability_table_counts_visible_pointers_per_workload_and_policy(reachability_table):
    # W-GURU judged three pointers (Lineage, Manifest kind, listTiers' operationId), W-BIG one (Dog's microchip
    # code). A render with no text (Manifest's library failure, listTiers over the cap) counts as not visible.
    _, records = reachability_table
    assert {
        (record["workload"], record["policy"]): (float(record["pointers"]), float(record["visible"]))
        for record in records
    } == {
        ("w-big", "deref-control"): (1.0, 1.0),
        ("w-big", "pointers"): (1.0, 0.0),
        ("w-big", "inline-stub"): (1.0, 1.0),
        ("w-big", "budgeted-1k"): (1.0, 1.0),
        ("w-big", "budgeted-4k"): (1.0, 1.0),
        ("w-big", "budgeted-16k"): (1.0, 1.0),
        ("w-guru", "deref-control"): (3.0, 1.0),
        ("w-guru", "pointers"): (3.0, 1.0),
        ("w-guru", "inline-stub"): (3.0, 3.0),
        ("w-guru", "budgeted-1k"): (3.0, 2.0),
        ("w-guru", "budgeted-4k"): (3.0, 3.0),
        ("w-guru", "budgeted-16k"): (3.0, 3.0),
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
        ("w-guru", "deref-control"): "0.3333",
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
    reported = []
    rescues = build_graph(RESCUES, RESCUES_NAME, RESCUES_SHA)
    measurements.judge_field(
        "w-guru", Document(RESCUES_NAME, rescues, [LIST_DOGS], [DOG_TARGET]), DOG_TARGET, reported.append
    )
    return read_table(measurements.reachability_table())


def test_reachability_table_has_no_row_for_a_workload_with_no_judged_pointer(w_guru_only_reachability):
    _, records = w_guru_only_reachability
    assert sorted((record["workload"], record["policy"]) for record in records) == sorted(
        ("w-guru", policy) for policy in POLICIES
    )
