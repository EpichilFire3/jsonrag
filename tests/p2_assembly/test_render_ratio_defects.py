"""A written text whose ratio of tokens to minified's is under its serialisation's bound is a defect
(.spec/p2-assembly-card.md, Addendum 9 Behaviour 80 and Failure 86; ticket #81 criterion 2).

Every text written in serialisation s, a budgeted pass or any other render, has its ratio, tokens in s over tokens in
minified, checked against r: 0.75 for unquoted and 0.95 for pretty, yaml, ts-like and flat-paths. A ratio below r is a
defect, and the defect names the operation, pass, serialisation and ratio, as
"<operation id> <policy> <serialisation> pass <n> ratio <r>" (ratio_defects). A ratio at r is not below it (ledger ruling
R5). A render with no text, over the node cap, has no ratio to check (ruling R6). The ratio is written as a decimal
fraction (ruling R4); the pass number's value is not fixed for a hand-built render, only that it is a number.

The ratio is decided when render_operation writes a text and is carried on Render.ratio_defect; ratio_defects and
check_renders report that field and do not recompute a ratio from Render.tokens. A render under its bound is therefore
reached only through render_operation, over a real operation whose unquoted text falls under its bound: document D1 of
the ledger's second bundle round. The hand-built renders here carry no defect and show that a render within or at its
bound is not named; the below-the-bound edges (just under 0.75, just under 0.95) have no spec-sourced input and are
ambiguous rows. The plan's check, before any LLM call, stops on such a render with a HarnessBugError that names it with
its pass and ratio (ruling R7).
"""

import copy
import re

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import Render, ratio_defects, render_operation
from p2_assembly.plan_2b import HarnessBugError, check_renders

ORDERS_GET = "w-guru-orders.json#/paths/~1orders/get"

# The examples document (ledger, Bundle round 2, document D1, counts measured in o200k_base): getX holds no reference,
# and its response schema's example holds 150 short members. Under deref-control, pointers and inline-stub alike its
# minified render counts 935 tokens and its unquoted render 637, a ratio of 0.681, under 0.75; pretty 1,422, yaml
# 1,089, ts-like 1,265 and flat-paths 2,585 are all over 0.95 of minified.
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
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "example": {f"k{index}": f"v{index}" for index in range(150)},
                                }
                            }
                        },
                    }
                },
            }
        }
    },
}

# Every serialisation within its bound against a minified count of 1,000.
WITHIN = {"pretty": 1300, "minified": 1000, "unquoted": 800, "ts-like": 1000, "yaml": 1000, "flat-paths": 1200}
OVER_CAP = Render(text="", is_round_trip=None, tokens=None, is_over_cap=True)


@pytest.fixture(scope="module")
def examples_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the examples document."""
    return OpenApiAdapter().build(copy.deepcopy(EXAMPLES), EXAMPLES_NAME, EXAMPLES_SHA)


def renders_at(tokens):
    """One render per serialisation, round-tripping, at the token counts given."""
    return {serialisation: Render(text="{}", is_round_trip=True, tokens=count) for serialisation, count in tokens.items()}


def defect_parts(defects):
    """Each defect line read by its format: the first four words, whether the fifth is a number, the sixth word and the
    seventh as a number."""
    return [
        (words[:4], words[4].isdigit(), words[5], float(words[6]))
        for words in (defect.split(" ") for defect in defects)
    ]


@pytest.mark.parametrize(
    ("change", "named"),
    [
        pytest.param({}, [], id="every-render-within-its-bound"),
        pytest.param({"unquoted": 750}, [], id="unquoted-at-0.75-is-no-defect"),
        pytest.param({"pretty": 950}, [], id="pretty-at-0.95-is-no-defect"),
        pytest.param({"flat-paths": 950}, [], id="flat-paths-at-0.95-is-no-defect"),
    ],
)
def test_ratio_defects_flags_a_render_only_below_its_serialisations_bound(change, named):
    renders = renders_at({**WITHIN, **change})
    assert [defect.split(" ")[2] for defect in ratio_defects(ORDERS_GET, "inline-stub", renders)] == named


def test_ratio_defects_finds_none_among_renders_over_the_node_cap():
    renders = {serialisation: OVER_CAP for serialisation in WITHIN}
    assert ratio_defects(ORDERS_GET, "inline-stub", renders) == []


@pytest.mark.parametrize("policy", ["deref-control", "pointers", "inline-stub"])
def test_ratio_defects_names_the_written_unquoted_render_of_an_operation_under_its_bound(policy, examples_graph):
    renders = render_operation(examples_graph, EXAMPLES_GET, policy)
    assert defect_parts(ratio_defects(EXAMPLES_GET, policy, renders)) == [
        ([EXAMPLES_GET, policy, "unquoted", "pass"], True, "ratio", pytest.approx(0.681, abs=0.01))
    ]


def test_check_renders_stops_with_a_harness_bug_on_a_render_under_its_ratio_bound(examples_graph):
    renders = [(EXAMPLES_GET, "inline-stub", render_operation(examples_graph, EXAMPLES_GET, "inline-stub"))]
    named = re.escape(f"{EXAMPLES_GET} inline-stub unquoted pass ") + r"\d+ ratio 0\.6"
    with pytest.raises(HarnessBugError, match=named):
        check_renders(renders)
