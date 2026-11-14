"""The decision rule's disqualifiers over the grid (.spec/p1-retrieval-build.md, Failure 17; ticket #30,
criteria 1, 2 and 10): a cell that failed a correctness check, or whose filter false-negative rate is
above 2 percent, is disqualified with its reason; a retriever whose p95 query latency is above 200 ms
loses every one of its cells with that reason. A retriever's p95 is its worst decision-set cell's p95,
and only grid rows on the decision set disqualify (orchestrator ruling R25 a). The false-negative
rate is a share (R23) and latency is in seconds, so the limits are 0.02 and 0.2.

Every row is a W-GURU decision-set grid row under bge-small-en-v1.5 unless the test says otherwise.
"""

import re

import pytest

from p1_retrieval.contracts import Check
from p1_retrieval.decision import decide

FAILED_CHECK = Check(name="every returned id exists", has_passed=False, detail="2 returned ids do not resolve")

FILTERED = "operation.full.none.dense.on"
FAILING = "operation+component.full.none.dense.off"
HYBRID_CELLS = ("operation.full.none.hybrid.off", "operation.terse.none.hybrid.off", "operation.full.none.hybrid.on")

# Seven eligible cells: recall@10 and mean injected tokens at k = 10.
GRID = {
    "operation.full.none.dense.off": {"recall": 0.90, "tokens": 450.0},
    "operation.terse.none.dense.off": {"recall": 0.89, "tokens": 445.0},
    FILTERED: {"recall": 0.89, "tokens": 450.0},
    "operation.full.none.hybrid.off": {"recall": 0.88, "tokens": 500.0},
    "operation.terse.none.hybrid.off": {"recall": 0.87, "tokens": 500.0},
    "operation.full.none.hybrid.on": {"recall": 0.87, "tokens": 500.0},
    "operation+component.full.none.bm25-ident.off": {"recall": 0.70, "tokens": 300.0},
}


def grid_rows(build_summary, changes=None):
    """The grid's rows, each cell's measures updated by the changes given for it."""
    changes = changes or {}
    return [build_summary(cell, **{**measures, **changes.get(cell, {})}) for cell, measures in GRID.items()]


def reasons_by_cell(decision):
    return {disqualified.cell: " ".join(disqualified.reasons) for disqualified in decision.disqualified}


def test_cell_that_failed_a_correctness_check_is_disqualified_naming_the_check(build_summary, cell_of):
    rows = [*grid_rows(build_summary), build_summary(FAILING, recall=0.91, tokens=300.0, checks=(FAILED_CHECK,))]
    reasons = reasons_by_cell(decide(rows))
    assert "every returned id exists" in reasons[cell_of(FAILING)]


def test_only_the_cell_that_failed_a_check_is_disqualified(build_summary, cell_of):
    rows = [*grid_rows(build_summary), build_summary(FAILING, recall=0.91, tokens=300.0, checks=(FAILED_CHECK,))]
    decision = decide(rows)
    assert {disqualified.cell for disqualified in decision.disqualified} == {cell_of(FAILING)}


def test_disqualified_cell_is_neither_ranked_nor_carried(build_summary, cell_of):
    # The failing cell has the best recall@10 and by far the best recall per 1k injected tokens.
    rows = [*grid_rows(build_summary), build_summary(FAILING, recall=0.91, tokens=100.0, checks=(FAILED_CHECK,))]
    decision = decide(rows)
    assert cell_of(FAILING) not in (*decision.ranked, *decision.carried)


@pytest.mark.parametrize(
    ("rate", "is_disqualified"),
    [
        pytest.param(0.0, False, id="no-false-negative"),
        pytest.param(0.0199, False, id="just-under-2-percent"),
        pytest.param(0.02, False, id="exactly-2-percent"),
        pytest.param(0.0201, True, id="just-over-2-percent"),
        pytest.param(0.034, True, id="3.4-percent"),
        pytest.param(0.5, True, id="half-the-queries"),
    ],
)
def test_filter_false_negative_rate_above_2_percent_disqualifies_the_cell(rate, is_disqualified, build_summary, cell_of):
    decision = decide(grid_rows(build_summary, {FILTERED: {"false_negative": rate}}))
    assert (cell_of(FILTERED) in reasons_by_cell(decision)) is is_disqualified


def test_filter_false_negative_disqualification_names_the_rate(build_summary, cell_of):
    decision = decide(grid_rows(build_summary, {FILTERED: {"false_negative": 0.034}}))
    assert re.findall(r"false.negative", reasons_by_cell(decision)[cell_of(FILTERED)], re.IGNORECASE) != []


def test_grid_within_every_limit_disqualifies_nothing(build_summary):
    # Every filter-off cell carries a null rate; the filter-on cells carry 1 percent.
    decision = decide(grid_rows(build_summary))
    assert decision.disqualified == ()


@pytest.mark.parametrize(
    ("worst_p95", "disqualified"),
    [
        pytest.param(0.19, (), id="under-200-ms"),
        pytest.param(0.2, (), id="exactly-200-ms"),
        pytest.param(0.2001, HYBRID_CELLS, id="just-over-200-ms"),
        pytest.param(0.25, HYBRID_CELLS, id="250-ms"),
    ],
)
def test_retriever_whose_p95_latency_is_above_200_ms_loses_every_cell(worst_p95, disqualified, build_summary, cell_of):
    # One hybrid cell is slow; the other two hybrid cells and every dense cell answer at 50 ms.
    decision = decide(grid_rows(build_summary, {"operation.full.none.hybrid.off": {"p95": worst_p95}}))
    assert set(reasons_by_cell(decision)) == {cell_of(cell) for cell in disqualified}


def test_latency_disqualification_names_the_latency(build_summary, cell_of):
    decision = decide(grid_rows(build_summary, {"operation.full.none.hybrid.off": {"p95": 0.25}}))
    reason = reasons_by_cell(decision)[cell_of("operation.terse.none.hybrid.off")]
    assert re.findall(r"latency|p95", reason, re.IGNORECASE) != []


@pytest.mark.parametrize(
    ("cell", "off_decision_set"),
    [
        pytest.param(
            "operation.terse.none.dense.off",
            {"checks": (FAILED_CHECK,), "decisive": False},
            id="failed-check-on-small-w-guru-documents",
        ),
        pytest.param(
            "operation.full.none.hybrid.off",
            {"p95": 0.5, "workload": "w-big", "decisive": False},
            id="slow-retriever-on-w-big",
        ),
        pytest.param(
            FILTERED,
            {"false_negative": 0.5, "condition": "pooled", "decisive": False},
            id="false-negatives-in-the-pooled-scope",
        ),
    ],
)
def test_rows_off_the_decision_set_disqualify_nothing(cell, off_decision_set, build_summary):
    rows = [*grid_rows(build_summary), build_summary(cell, **off_decision_set)]
    assert decide(rows).disqualified == ()
