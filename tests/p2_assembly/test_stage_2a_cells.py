"""What stage 2a measures for one operation in each of the card's 36 cells (.spec/p2-assembly-card.md, Behaviour 6
and 7; ticket #58 criteria 1 and 2).

Stage 2a renders an operation under the six reference policies and six serialisations, with no LLM call, and for
each cell reports tokens, inlined coverage and round-trip fidelity. Tokens are counted under o200k_base and the three
model tokenizers; o200k_base decides. The model tokenizers are the external boundary, so Measurements gets the fixed
counter of tests/p2_assembly/conftest.py, whose counts are 50,001, 50,002 and 50,003 for any text.

Inlined coverage is the card's: of the distinct schema nodes reachable from parameters, request body and 2xx
responses, each cycle traversed once, the fraction present inline. Addendum 4, requirement 59 weights it by field
count: a reachable component weighs its own `properties` count, at least 1, and an operation's coverage is its
inlined weight over its reachable weight.

The hand document is built through the real OpenAPI adapter. getDog's 200 response references Dog, which
references Lineage, whose description is 1,500 words of "hello": 1,500 tokens under o200k_base whatever the
serialisation (tests/p2_assembly/test_budgeted_renders.py relies on the same). Its 404 response references Problem,
which a 2xx response does not reach. So two components are reachable, Dog (2 properties, weight 2) and Lineage (no
properties, weight 1), a reachable weight of 3:
- pointers inlines nothing: 0 of 3.
- deref-control and inline-stub inline every reference: 3 of 3.
- budgeted-1k keeps pass 1, Dog and Problem inlined and Lineage cut, since pass 2 holds the long text and is over
  1,000 tokens: Dog alone of the two, 2 of 3.
- budgeted-4k and budgeted-16k keep the whole expansion, about 1,500 tokens: 3 of 3.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.stage_2a import COUNTED, TOKENIZERS, Measurements

SHA = "a3f1c0e9b8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f1e0d9c8b7a6f5e4d3c2b1"
NAME = "kennels.json"
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
LOSSLESS = ["pretty", "minified", "unquoted"]
POLICIES = ["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
CELL_KEYS = sorted((policy, serialisation) for policy in POLICIES for serialisation in SIX)
FOUR_TOKENIZERS = ["deepseek-v4.1-flash", "gemma-4-31b", "gpt-oss-20b", "o200k_base"]

GET_DOG = "kennels.json#/paths/~1dogs~1{dogId}/get"

HELLO_1500 = " ".join(["hello"] * 1500)

DOG = {
    "properties": {
        "lineage": {"$ref": "#/components/schemas/Lineage"},
        "name": {"description": "Registered call name", "type": "string"},
    },
    "type": "object",
}
LINEAGE = {"description": HELLO_1500, "type": "string"}
PROBLEM = {
    "properties": {"detail": {"description": "Why no dog was found", "type": "string"}},
    "type": "object",
}

GET_DOG_OPERATION = {
    "operationId": "getDog",
    "parameters": [{"in": "path", "name": "dogId", "required": True, "schema": {"type": "string"}}],
    "responses": {
        "200": {
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Dog"}}},
            "description": "The dog",
        },
        "404": {
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Problem"}}},
            "description": "No such dog",
        },
    },
    "x-kennel-club": "fci-group-6",
}

KENNELS = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Registry Service", "version": "1.2.0"},
    "paths": {"/dogs/{dogId}": {"get": GET_DOG_OPERATION}},
    "components": {"schemas": {"Dog": DOG, "Lineage": LINEAGE, "Problem": PROBLEM}},
}


def build_kennels_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the kennels document."""
    return OpenApiAdapter().build(copy.deepcopy(KENNELS), NAME, SHA)


@pytest.fixture(scope="module")
def get_dog_measurements(model_counter):
    """getDog measured once for W-BIG, in every cell."""
    measurements = Measurements(model_counter)
    reported = []
    measurements.measure("w-big", NAME, build_kennels_graph(), GET_DOG, reported.append)
    return measurements


def cells_of(measurements, policy):
    """The measured cells of one policy, by serialisation."""
    return {cell.serialisation: cell for cell in measurements.cells if cell.policy == policy}


def test_counted_tokenizers_are_o200k_base_first_and_the_three_models():
    assert (COUNTED[0], sorted(COUNTED)) == ("o200k_base", FOUR_TOKENIZERS)


def test_model_tokenizers_are_deepseek_gemma_and_gpt_oss():
    assert sorted(TOKENIZERS) == ["deepseek-v4.1-flash", "gemma-4-31b", "gpt-oss-20b"]


def test_measuring_an_operation_yields_one_cell_per_policy_and_serialisation(get_dog_measurements):
    assert sorted((cell.policy, cell.serialisation) for cell in get_dog_measurements.cells) == CELL_KEYS


def test_measuring_an_operation_opens_no_network_connection(get_dog_measurements, model_counter, no_hosted_endpoint):
    # get_dog_measurements has measured once before the guard is on, so o200k_base's encoding is already loaded;
    # this measurement opens no connection off the machine, so it calls no model.
    measurements = Measurements(model_counter)
    reported = []
    measurements.measure("w-big", NAME, build_kennels_graph(), GET_DOG, reported.append)
    assert sorted((cell.policy, cell.serialisation) for cell in measurements.cells) == CELL_KEYS


def test_every_cell_carries_the_workload_it_was_measured_for(get_dog_measurements):
    assert {cell.workload for cell in get_dog_measurements.cells} == {"w-big"}


def test_every_cell_counts_tokens_under_the_four_tokenizers(get_dog_measurements):
    assert {tuple(sorted(cell.tokens)) for cell in get_dog_measurements.cells} == {tuple(FOUR_TOKENIZERS)}


def test_cell_model_counts_are_the_model_tokenizers_counts(get_dog_measurements):
    assert {
        (cell.tokens["deepseek-v4.1-flash"], cell.tokens["gemma-4-31b"], cell.tokens["gpt-oss-20b"])
        for cell in get_dog_measurements.cells
    } == {(50_001, 50_002, 50_003)}


def test_cell_o200k_base_count_of_a_render_cut_under_1k_is_within_1000(get_dog_measurements):
    cells = cells_of(get_dog_measurements, "budgeted-1k")
    assert {serialisation: cell.tokens["o200k_base"] <= 1000 for serialisation, cell in cells.items()} == {
        "flat-paths": True,
        "minified": True,
        "pretty": True,
        "ts-like": True,
        "unquoted": True,
        "yaml": True,
    }


def test_cell_o200k_base_count_of_the_whole_expansion_holds_the_long_text(get_dog_measurements):
    # The deref-control render holds the 1,500-token description once, and more besides.
    cells = cells_of(get_dog_measurements, "deref-control")
    assert {serialisation: cell.tokens["o200k_base"] >= 1500 for serialisation, cell in cells.items()} == {
        "flat-paths": True,
        "minified": True,
        "pretty": True,
        "ts-like": True,
        "unquoted": True,
        "yaml": True,
    }


@pytest.mark.parametrize(
    ("policy", "coverage"),
    [
        pytest.param("pointers", 0.0, id="pointers-inlines-nothing"),
        pytest.param("deref-control", 1.0, id="deref-control-inlines-both"),
        pytest.param("inline-stub", 1.0, id="inline-stub-inlines-both"),
        pytest.param("budgeted-1k", 2 / 3, id="budgeted-1k-cuts-lineage"),
        pytest.param("budgeted-4k", 1.0, id="budgeted-4k-keeps-the-whole-expansion"),
        pytest.param("budgeted-16k", 1.0, id="budgeted-16k-keeps-the-whole-expansion"),
    ],
)
def test_cell_coverage_is_the_fraction_of_reachable_components_present_inline(policy, coverage, get_dog_measurements):
    cells = cells_of(get_dog_measurements, policy)
    assert {serialisation: cell.coverage for serialisation, cell in cells.items()} == pytest.approx(
        dict.fromkeys(SIX, coverage)
    )


@pytest.mark.parametrize("policy", POLICIES)
def test_lossless_cells_pass_round_trip(policy, get_dog_measurements):
    cells = cells_of(get_dog_measurements, policy)
    assert {serialisation: cells[serialisation].is_round_trip for serialisation in LOSSLESS} == {
        "pretty": True,
        "minified": True,
        "unquoted": True,
    }
