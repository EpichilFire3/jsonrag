"""Budgeted pass search judges a pass by its minified size before writing it (.spec/p2-assembly-card.md, Addendum 9
Behaviour 80, as requirement 4 says; ticket #81 criteria 1 and 3).

A budgeted policy keeps the deepest pass under its budget. A pass is over budget b in serialisation s, unwritten, when
its minified o200k_base count exceeds b / r, where r is 0.75 for unquoted and 0.95 for pretty, yaml, ts-like and
flat-paths. The kept render is the one a search that wrote every pass would keep, so the tests here assert the kept pass,
derived by hand, in every serialisation. Round-trip is checked on the render each budget keeps. Every written text has
its ratio to minified checked against r, and a text within its bound is no defect.

The hand document is built through the real OpenAPI adapter. Each long text is words of "hello": o200k_base reads the
first word as one token and each later " hello" as one more (tests/p2_assembly/test_budgeted_renders.py relies on the
same), and no other string in the document holds "hello", so the count of "hello" in a render names the pass it holds,
in every serialisation.

inspectInspection (GET /inspections) carries 600 words in its own description and references Inspection, whose
description is 2,000 words and whose one property references Report, a string of 37,400 words. Pass 0 is the operation
unexpanded (600 hellos, its reference as written), within 1,000 tokens. Pass 1 inlines Inspection and cuts Report with
one $omitted marker (2,600 hellos), over 1,000 and within 4,000. Pass 2 inlines Report: 40,000 hellos, a minified count
of 40,000 tokens and some dozens of structure, over 16,000 / 0.75 and 16,000 / 0.95 (ticket criterion 1, ledger ruling
R1). So budgeted-1k keeps pass 0 and budgeted-4k and budgeted-16k keep pass 1, none of them flagged over budget, in all
six serialisations. Every pass is mostly hello text, which reads the same in every serialisation, so each written text
is within its ratio bound.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import RATIO_BOUNDS, ratio_defects, render_operation

SHA = "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
NAME = "inspections.json"
INSPECT = "inspections.json#/paths/~1inspections/get"
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
LOSSLESS = ["pretty", "minified", "unquoted"]
BOUNDED = ["flat-paths", "pretty", "ts-like", "unquoted", "yaml"]
BUDGETED = ["budgeted-1k", "budgeted-4k", "budgeted-16k"]


def hello(words):
    """A text of the given number of words of "hello", one o200k_base token each."""
    return " ".join(["hello"] * words)


INSPECTION = {
    "description": hello(2000),
    "properties": {"report": {"$ref": "#/components/schemas/Report"}},
    "type": "object",
}
REPORT = {"description": hello(37400), "type": "string"}

INSPECT_OPERATION = {
    "description": hello(600),
    "operationId": "inspectInspection",
    "responses": {
        "200": {
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Inspection"}}},
            "description": "The inspection",
        },
    },
}

INSPECTIONS = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Inspection Service", "version": "1.0.0"},
    "paths": {"/inspections": {"get": INSPECT_OPERATION}},
    "components": {"schemas": {"Inspection": INSPECTION, "Report": REPORT}},
}


@pytest.fixture(scope="module")
def inspections_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the inspections document."""
    return OpenApiAdapter().build(copy.deepcopy(INSPECTIONS), NAME, SHA)


def test_ratio_bounds_are_three_quarters_for_unquoted_and_ninety_five_hundredths_for_the_others():
    bounds = {serialisation: RATIO_BOUNDS[serialisation] for serialisation in BOUNDED}
    assert bounds == pytest.approx({"flat-paths": 0.95, "pretty": 0.95, "ts-like": 0.95, "unquoted": 0.75, "yaml": 0.95})


# The kept pass by hand: its count of "hello", its count of $omitted markers, and whether it is flagged over budget.
KEPT = [
    pytest.param("budgeted-1k", (600, 0, False), id="budgeted-1k-keeps-pass-0"),
    pytest.param("budgeted-4k", (2600, 1, False), id="budgeted-4k-keeps-pass-1"),
    pytest.param("budgeted-16k", (2600, 1, False), id="budgeted-16k-keeps-pass-1-not-the-40000-token-pass"),
]


@pytest.mark.parametrize(("policy", "kept"), KEPT)
@pytest.mark.parametrize("serialisation", SIX)
def test_budgeted_render_keeps_the_deepest_pass_within_its_budget(serialisation, policy, kept, inspections_graph):
    render = render_operation(inspections_graph, INSPECT, policy)[serialisation]
    assert (render.text.count("hello"), render.text.count("$omitted"), render.is_over_budget) == kept


@pytest.mark.parametrize("policy", BUDGETED)
@pytest.mark.parametrize("serialisation", LOSSLESS)
def test_budgeted_kept_render_carries_its_round_trip_result(serialisation, policy, inspections_graph):
    assert render_operation(inspections_graph, INSPECT, policy)[serialisation].is_round_trip is True


@pytest.mark.parametrize("policy", BUDGETED)
def test_budgeted_renders_within_every_bound_have_no_ratio_defect(policy, inspections_graph):
    renders = render_operation(inspections_graph, INSPECT, policy)
    assert ratio_defects(INSPECT, policy, renders) == []


# The examples document (ledger, Bundle round 2, document D2, counts measured in o200k_base): getX references A, whose
# example holds 150 short members and whose property b references B, a string of 300 words of hello. Pass 0 is the
# operation unexpanded, pass 1 inlines A and cuts B, pass 2 inlines B. Pass 1: minified 950, unquoted 651. Pass 2:
# minified 1,247, unquoted 947. Under budgeted-1k the unquoted bound is 1,000 / 0.75 = 1,333: pass 2's minified count
# is over the budget but not over the bound, so pass 2 is written in unquoted and, at 947 tokens, kept. In minified,
# pass 2 is over 1,000 and pass 1 is kept. Pass 1 in unquoted is a written text at 651 / 950 = 0.685 of minified, under
# 0.75: a defect in a pass the search writes and discards (ledger ruling R11).
EXAMPLES_NAME = "t.json"
EXAMPLES_SHA = "0" * 64
EXAMPLES_GET = "t.json#/paths/~1x/get"
EXAMPLES = {
    "openapi": "3.0.3",
    "info": {"title": "t", "version": "1"},
    "paths": {
        "/x": {
            "get": {
                "operationId": "getX",
                "responses": {
                    "200": {
                        "description": "ok",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/A"}}},
                    }
                },
            }
        }
    },
    "components": {
        "schemas": {
            "A": {
                "type": "object",
                "properties": {"b": {"$ref": "#/components/schemas/B"}},
                "example": {f"k{index}": f"v{index}" for index in range(150)},
            },
            "B": {"type": "string", "description": hello(300)},
        }
    },
}


@pytest.fixture(scope="module")
def examples_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the examples document."""
    return OpenApiAdapter().build(copy.deepcopy(EXAMPLES), EXAMPLES_NAME, EXAMPLES_SHA)


@pytest.mark.parametrize(
    ("serialisation", "kept"),
    [
        pytest.param("unquoted", (300, 0, False), id="unquoted-keeps-pass-2-minified-over-budget-within-budget-over-r"),
        pytest.param("minified", (0, 1, False), id="minified-keeps-pass-1"),
    ],
)
def test_budgeted_1k_keeps_a_pass_whose_minified_count_is_over_the_budget_but_not_over_budget_over_r(
    serialisation, kept, examples_graph
):
    render = render_operation(examples_graph, EXAMPLES_GET, "budgeted-1k")[serialisation]
    assert (render.text.count("hello"), render.text.count("$omitted"), render.is_over_budget) == kept


def test_ratio_defects_names_a_written_budgeted_pass_under_its_bound_that_the_search_discards(examples_graph):
    renders = render_operation(examples_graph, EXAMPLES_GET, "budgeted-1k")
    defects = [defect.split(" ") for defect in ratio_defects(EXAMPLES_GET, "budgeted-1k", renders)]
    assert [(words[:5], words[5], float(words[6])) for words in defects] == [
        ([EXAMPLES_GET, "budgeted-1k", "unquoted", "pass", "1"], "ratio", pytest.approx(0.685, abs=0.01))
    ]
