"""The embedding re-check (.spec/p1-retrieval-build.md, Behaviours 9 and 14; ticket #30, criteria 9 and
10; orchestrator ruling R25 a): under text-embedding-3-large, on W-GURU's decision set and on W-REST,
each carried configuration is compared with the best E = full cell where its E is not full, and with
the best H = long cell where its H is not long. A loss beyond the 3-point margin (exactly 3 points a
tie) is an E x M or H x M interaction for Gate 2. Rows off the decision set (W-BIG) decide nothing.
A re-checked configuration (carried, best E = full or best H = long) with no decisive row on W-GURU
or W-REST is refused with ValueError (orchestrator ruling R25 e; surface after fix wave 1).

The grid carries C1 = operation.terse.none.dense.off and C2 = operation+component.terse.none.dense.off
(recall per 1k 3.0 and 2.5); the best E = full cell is BF = operation.full.none.dense.off and the best
H = long cell BL = operation.terse.long.dense.off, each leading its group of dense filter-off cells on
recall@10, recall per 1k and human recall@5.
"""

import pytest

from p1_retrieval.decision import decide, recheck

C1 = "operation.terse.none.dense.off"
C2 = "operation+component.terse.none.dense.off"
BF = "operation.full.none.dense.off"
BL = "operation.terse.long.dense.off"
RECHECK_MODEL = "text-embedding-3-large"

GRID = {
    C1: {"recall": 0.90, "tokens": 300.0, "human_recall": 0.70},
    C2: {"recall": 0.89, "tokens": 356.0, "human_recall": 0.70},
    BF: {"recall": 0.91, "tokens": 455.0, "human_recall": 0.70},
    BL: {"recall": 0.905, "tokens": 475.0, "human_recall": 0.70},
    "operation.full.long.dense.off": {"recall": 0.88, "tokens": 500.0, "human_recall": 0.60},
    "operation+component.full.none.dense.off": {"recall": 0.80, "tokens": 500.0, "human_recall": 0.60},
}

# W-GURU: C1 loses to BF by 6 points (E x M) and ties BL 2 points down; C2 ties both.
# W-REST: C1 beats both; C2 ties BF 2 points down and loses to BL by 5 points (H x M).
RECALLS = {
    ("w-guru", C1): 0.80,
    ("w-guru", C2): 0.84,
    ("w-guru", BF): 0.86,
    ("w-guru", BL): 0.82,
    ("w-rest", C1): 0.80,
    ("w-rest", C2): 0.70,
    ("w-rest", BF): 0.72,
    ("w-rest", BL): 0.75,
}


def grid_rows(build_summary, grid=GRID):
    return [build_summary(cell, **fields) for cell, fields in grid.items()]


def recheck_rows(build_summary, recalls, **fields):
    return [
        build_summary(
            cell, stage="recheck", model=RECHECK_MODEL, workload=workload, recall=recall, tokens=400.0, **fields
        )
        for (workload, cell), recall in recalls.items()
    ]


def triples(comparisons):
    return {(comparison.workload, comparison.cell, comparison.versus) for comparison in comparisons}


def test_recheck_scenario_names_the_best_full_and_best_long_cells(build_summary, cell_of):
    decision = decide(grid_rows(build_summary))
    assert (decision.carried, decision.best_full, decision.best_long) == (
        (cell_of(C1), cell_of(C2)),
        cell_of(BF),
        cell_of(BL),
    )


def test_recheck_reports_each_loss_beyond_the_margin_as_an_interaction(build_summary, cell_of):
    result = recheck(decide(grid_rows(build_summary)), recheck_rows(build_summary, RECALLS))
    assert triples(result.interactions) == {
        ("w-guru", cell_of(C1), cell_of(BF)),
        ("w-rest", cell_of(C2), cell_of(BL)),
    }


def test_recheck_compares_carried_configurations_whose_e_is_not_full_with_the_best_full_cell(build_summary, cell_of):
    result = recheck(decide(grid_rows(build_summary)), recheck_rows(build_summary, RECALLS))
    assert triples(result.embedded_text) == {
        ("w-guru", cell_of(C1), cell_of(BF)),
        ("w-rest", cell_of(C1), cell_of(BF)),
        ("w-guru", cell_of(C2), cell_of(BF)),
        ("w-rest", cell_of(C2), cell_of(BF)),
    }


def test_recheck_compares_carried_configurations_whose_h_is_not_long_with_the_best_long_cell(build_summary, cell_of):
    result = recheck(decide(grid_rows(build_summary)), recheck_rows(build_summary, RECALLS))
    assert triples(result.breadcrumb) == {
        ("w-guru", cell_of(C1), cell_of(BL)),
        ("w-rest", cell_of(C1), cell_of(BL)),
        ("w-guru", cell_of(C2), cell_of(BL)),
        ("w-rest", cell_of(C2), cell_of(BL)),
    }


# Both carried configurations already have E = full and H = long.
FULL_AND_LONG = {
    "operation.full.long.dense.off": {"recall": 0.90, "tokens": 300.0, "human_recall": 0.70},
    "operation+component.full.long.dense.off": {"recall": 0.89, "tokens": 356.0, "human_recall": 0.70},
    "operation.full.none.dense.off": {"recall": 0.88, "tokens": 500.0, "human_recall": 0.60},
    "operation.terse.long.dense.off": {"recall": 0.88, "tokens": 500.0, "human_recall": 0.60},
}


def test_recheck_makes_no_comparison_for_a_carried_configuration_already_full_and_long(build_summary):
    recalls = {(workload, cell): 0.80 for workload in ("w-guru", "w-rest") for cell in FULL_AND_LONG}
    result = recheck(decide(grid_rows(build_summary, FULL_AND_LONG)), recheck_rows(build_summary, recalls))
    assert (result.embedded_text, result.breadcrumb) == ((), ())


@pytest.mark.parametrize(
    ("c1_recall", "interactions"),
    [
        pytest.param(0.22, set(), id="exactly-3-points-below-the-best-full-cell"),
        pytest.param(0.2199, {("w-guru", C1, BF)}, id="just-over-3-points-below-the-best-full-cell"),
    ],
)
def test_recheck_interaction_at_the_margin(c1_recall, interactions, build_summary, cell_of):
    recalls = {
        ("w-guru", C1): c1_recall,
        ("w-guru", C2): 0.25,
        ("w-guru", BF): 0.25,
        ("w-guru", BL): 0.22,
        ("w-rest", C1): 0.25,
        ("w-rest", C2): 0.25,
        ("w-rest", BF): 0.25,
        ("w-rest", BL): 0.25,
    }
    result = recheck(decide(grid_rows(build_summary)), recheck_rows(build_summary, recalls, human_recall=0.10))
    assert triples(result.interactions) == {
        (workload, cell_of(cell), cell_of(versus)) for workload, cell, versus in interactions
    }


@pytest.mark.parametrize(
    ("missing", "off_set"),
    [
        pytest.param(("w-rest", C1), [], id="carried-without-w-rest"),
        pytest.param(("w-guru", C2), [], id="carried-without-w-guru"),
        pytest.param(("w-rest", BF), [], id="best-full-without-w-rest"),
        pytest.param(("w-guru", BL), [], id="best-long-without-w-guru"),
        pytest.param(("w-rest", C1), [("w-rest", C1)], id="carried-with-only-an-off-set-w-rest-row"),
    ],
)
def test_recheck_refuses_a_configuration_without_a_decisive_row_on_a_recheck_workload(missing, off_set, build_summary):
    # The error's message is not specified; the refusal is.
    recalls = {key: recall for key, recall in RECALLS.items() if key != missing}
    off_set_recalls = {key: 0.80 for key in off_set}
    rows = [*recheck_rows(build_summary, recalls), *recheck_rows(build_summary, off_set_recalls, decisive=False)]
    with pytest.raises(ValueError):
        recheck(decide(grid_rows(build_summary)), rows)


@pytest.mark.parametrize(
    ("workload", "condition"),
    [
        pytest.param("w-big", "own", id="w-big"),
        pytest.param("w-guru", "own", id="small-w-guru-documents"),
    ],
)
def test_recheck_rows_off_the_decision_set_add_no_interaction(workload, condition, build_summary, cell_of):
    # Off the decision set, both carried configurations lose to BF and BL by 50 points.
    off_decision_set = {
        (workload, C1): 0.30,
        (workload, C2): 0.30,
        (workload, BF): 0.80,
        (workload, BL): 0.80,
    }
    rows = [
        *recheck_rows(build_summary, RECALLS),
        *recheck_rows(build_summary, off_decision_set, condition=condition, decisive=False),
    ]
    result = recheck(decide(grid_rows(build_summary)), rows)
    assert triples(result.interactions) == {
        ("w-guru", cell_of(C1), cell_of(BF)),
        ("w-rest", cell_of(C2), cell_of(BL)),
    }
