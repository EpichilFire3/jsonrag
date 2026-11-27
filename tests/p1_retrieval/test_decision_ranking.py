"""The decision rule's ordering over the grid (.spec/p1-retrieval-build.md, Behaviours 1 and 9; ticket
#30, criteria 3 to 6 and 10; orchestrator rulings R4 and R25 a). Among eligible cells whose recall@10
is within 3 points of the best eligible cell, cells are ordered by recall@10 per 1k injected tokens,
then recall@5 on human-style queries, then the card's complexity order, then cell id; the top two are
carried, or one when only one is eligible. The best E = full and the best H = long cell are taken
among dense cells with F as the first carried configuration has it. The short-breadcrumb conditional
fires for each (P, E, R, F) combination whose H = none and H = long recall@10 differ outside the
margin, exactly 3 points being inside. Only grid rows on the decision set decide anything.

Recall is a share, so 3 points is 0.03; the exact-boundary rows use 0.25 against 0.22, whose
difference in doubles is exactly 0.03. Every row is a W-GURU decision-set grid row under
bge-small-en-v1.5 with human recall@5 of 0.20 unless the test says otherwise.
"""

import pytest

from p1_retrieval.contracts import Check
from p1_retrieval.decision import decide, is_within_margin

FAILED_CHECK = Check(name="every returned id exists", has_passed=False, detail="2 returned ids do not resolve")


def rows_of(build_summary, measures):
    """One row per cell id, with the measures given for it."""
    return [build_summary(cell, **fields) for cell, fields in measures.items()]


def cells(cell_of, *cell_ids):
    return tuple(cell_of(cell_id) for cell_id in cell_ids)


# Recall per 1k injected tokens: 1.5, 2.0, 2.5, and 5.0 for the control, 5 points below the best.
WITHIN_MARGIN = {
    "operation.full.none.dense.off": {"recall": 0.90, "tokens": 600.0},
    "operation.terse.none.dense.off": {"recall": 0.89, "tokens": 445.0},
    "operation+component.full.none.dense.off": {"recall": 0.88, "tokens": 352.0},
    "recursive-json.none.dense.off": {"recall": 0.85, "tokens": 170.0},
}


def test_rule_orders_cells_within_the_margin_by_recall_per_1k_injected_tokens(build_summary, cell_of):
    decision = decide(rows_of(build_summary, WITHIN_MARGIN))
    assert decision.ranked == cells(
        cell_of,
        "operation+component.full.none.dense.off",
        "operation.terse.none.dense.off",
        "operation.full.none.dense.off",
    )


def test_rule_carries_the_top_two_cells(build_summary, cell_of):
    decision = decide(rows_of(build_summary, WITHIN_MARGIN))
    assert decision.carried == cells(
        cell_of, "operation+component.full.none.dense.off", "operation.terse.none.dense.off"
    )


@pytest.mark.parametrize(
    ("candidate_recall", "expected"),
    [
        pytest.param(
            0.22, ("operation.terse.none.dense.off", "operation.full.none.dense.off"), id="exactly-3-points-below"
        ),
        pytest.param(0.2199, ("operation.full.none.dense.off",), id="just-over-3-points-below"),
    ],
)
def test_margin_takes_a_cell_exactly_3_points_below_the_best(candidate_recall, expected, build_summary, cell_of):
    # The candidate has twice the best cell's recall per 1k injected tokens.
    rows = [
        build_summary("operation.full.none.dense.off", recall=0.25, tokens=250.0, human_recall=0.10),
        build_summary("operation.terse.none.dense.off", recall=candidate_recall, tokens=110.0, human_recall=0.10),
    ]
    assert decide(rows).ranked == cells(cell_of, *expected)


@pytest.mark.parametrize(
    ("difference", "expected"),
    [
        pytest.param(0.0, True, id="no-difference"),
        pytest.param(0.0299, True, id="just-under-3-points"),
        pytest.param(0.03, True, id="exactly-3-points"),
        pytest.param(0.0301, False, id="just-over-3-points"),
    ],
)
def test_margin_rule_takes_exactly_3_points_as_within(difference, expected):
    assert is_within_margin(difference) is expected


def test_recall_per_1k_precedes_human_recall_at_5(build_summary, cell_of):
    rows = [
        build_summary("operation.full.none.dense.off", recall=0.90, tokens=450.0, human_recall=0.80),
        build_summary("operation.terse.none.dense.off", recall=0.90, tokens=300.0, human_recall=0.30),
    ]
    assert decide(rows).ranked == cells(cell_of, "operation.terse.none.dense.off", "operation.full.none.dense.off")


def test_human_recall_at_5_breaks_a_tie_on_recall_per_1k(build_summary, cell_of):
    rows = [
        build_summary("operation.full.none.dense.off", recall=0.90, tokens=450.0, human_recall=0.60),
        build_summary("operation.terse.none.dense.off", recall=0.90, tokens=450.0, human_recall=0.70),
    ]
    assert decide(rows).ranked == cells(cell_of, "operation.terse.none.dense.off", "operation.full.none.dense.off")


def test_simpler_cell_wins_a_tie_on_both_measures(build_summary, cell_of):
    # The dense cell without a breadcrumb has one index and 100 segments; the hybrid cell with the long
    # breadcrumb has two indexes and 120 segments. Its id sorts first, so only complexity puts it second.
    rows = [
        build_summary("operation.full.none.dense.off", recall=0.90, tokens=450.0, human_recall=0.50, segments=100),
        build_summary("operation.full.long.hybrid.off", recall=0.90, tokens=450.0, human_recall=0.50, segments=120),
    ]
    assert decide(rows).ranked == cells(cell_of, "operation.full.none.dense.off", "operation.full.long.hybrid.off")


# Two cells tied on every measure and every complexity attribute, and a third below them.
EXACT_TIE = {
    "operation.terse.none.dense.off": {"recall": 0.90, "tokens": 450.0, "human_recall": 0.50},
    "operation.full.none.dense.off": {"recall": 0.90, "tokens": 450.0, "human_recall": 0.50},
    "operation+component.terse.none.dense.off": {"recall": 0.89, "tokens": 500.0, "human_recall": 0.50},
}


def test_exact_tie_is_broken_by_cell_id(build_summary, cell_of):
    decision = decide(rows_of(build_summary, EXACT_TIE))
    assert decision.ranked == cells(
        cell_of,
        "operation.full.none.dense.off",
        "operation.terse.none.dense.off",
        "operation+component.terse.none.dense.off",
    )


def test_two_runs_over_the_same_rows_in_another_order_decide_the_same(build_summary):
    rows = rows_of(build_summary, EXACT_TIE)
    assert decide(rows) == decide(list(reversed(rows)))


@pytest.mark.parametrize(
    "others",
    [
        pytest.param({"checks": (FAILED_CHECK,)}, id="others-disqualified"),
        pytest.param({"recall": 0.80}, id="others-outside-the-margin"),
    ],
)
def test_rule_carries_one_cell_when_only_one_is_eligible(others, build_summary, cell_of):
    rows = [
        build_summary("operation.full.none.dense.off", recall=0.90, tokens=450.0),
        build_summary("operation.terse.none.dense.off", **{"recall": 0.89, "tokens": 300.0, **others}),
        build_summary("operation+component.full.none.dense.off", **{"recall": 0.89, "tokens": 350.0, **others}),
    ]
    assert decide(rows).carried == cells(cell_of, "operation.full.none.dense.off")


def test_disqualified_cell_does_not_set_the_margin(build_summary, cell_of):
    # The failing cell is 9 and 11 points above the two eligible cells.
    rows = [
        build_summary("operation+component.full.none.dense.off", recall=0.99, tokens=450.0, checks=(FAILED_CHECK,)),
        build_summary("operation.full.none.dense.off", recall=0.90, tokens=450.0),
        build_summary("operation.terse.none.dense.off", recall=0.88, tokens=352.0),
    ]
    assert decide(rows).ranked == cells(cell_of, "operation.terse.none.dense.off", "operation.full.none.dense.off")


# The first carried configuration is a filtered BM25 cell. Among dense cells with the filter on, the
# best E = full cell and the best H = long cell each lead their group on recall@10, recall per 1k and
# human recall@5; a dense cell with the filter off and a hybrid cell beat each of them on all three.
# Recall per 1k: C1 3.0, C2 2.5, hybrid 2.04, D1 2.0, D2 1.96, F1 1.9, L1 1.9, F2 1.58.
BEST_OF_GROUP = {
    "operation.terse.none.bm25-ident.on": {"recall": 0.96, "tokens": 320.0},
    "operation.terse.none.bm25-ident.off": {"recall": 0.95, "tokens": 380.0},
    "operation.full.long.hybrid.on": {"recall": 0.96, "tokens": 470.0, "human_recall": 0.90},
    "operation.full.none.dense.off": {"recall": 0.97, "tokens": 485.0, "human_recall": 0.90},
    "operation.terse.long.dense.off": {"recall": 0.96, "tokens": 490.0, "human_recall": 0.90},
    "operation.full.none.dense.on": {"recall": 0.95, "tokens": 500.0, "human_recall": 0.80},
    "operation.terse.long.dense.on": {"recall": 0.95, "tokens": 500.0, "human_recall": 0.70},
    "operation+component.full.long.dense.on": {"recall": 0.945, "tokens": 600.0, "human_recall": 0.60},
}


def test_best_of_group_scenario_carries_the_filtered_bm25_cell_first(build_summary, cell_of):
    decision = decide(rows_of(build_summary, BEST_OF_GROUP))
    assert decision.carried == cells(
        cell_of, "operation.terse.none.bm25-ident.on", "operation.terse.none.bm25-ident.off"
    )


def test_best_full_cell_is_the_best_dense_cell_with_the_carried_filter(build_summary, cell_of):
    decision = decide(rows_of(build_summary, BEST_OF_GROUP))
    assert decision.best_full == cell_of("operation.full.none.dense.on")


def test_best_long_cell_is_the_best_dense_cell_with_the_carried_filter(build_summary, cell_of):
    decision = decide(rows_of(build_summary, BEST_OF_GROUP))
    assert decision.best_long == cell_of("operation.terse.long.dense.on")


# H = none against H = long per (P, E, R, F): 10 points apart either way, exactly 3, and 1.
CONDITIONAL = {
    "operation.full.none.dense.off": {"recall": 0.90},
    "operation.full.long.dense.off": {"recall": 0.80},
    "operation.terse.none.dense.off": {"recall": 0.70},
    "operation.terse.long.dense.off": {"recall": 0.80},
    "operation+component.full.none.dense.off": {"recall": 0.25},
    "operation+component.full.long.dense.off": {"recall": 0.22},
    "recursive-json.none.dense.off": {"recall": 0.60},
    "recursive-json.long.dense.off": {"recall": 0.61},
}


def test_conditional_names_the_short_cells_where_none_and_long_differ_outside_the_margin(build_summary, cell_of):
    decision = decide(rows_of(build_summary, CONDITIONAL))
    assert set(decision.conditional) == {
        cell_of("operation.full.short.dense.off"),
        cell_of("operation.terse.short.dense.off"),
    }


@pytest.mark.parametrize(
    ("none_recall", "long_recall", "expected"),
    [
        pytest.param(0.25, 0.22, (), id="none-exactly-3-points-above"),
        pytest.param(0.22, 0.25, (), id="long-exactly-3-points-above"),
        pytest.param(0.25, 0.2199, ("operation.full.short.dense.off",), id="none-just-over-3-points-above"),
        pytest.param(0.2199, 0.25, ("operation.full.short.dense.off",), id="long-just-over-3-points-above"),
    ],
)
def test_conditional_at_the_margin(none_recall, long_recall, expected, build_summary, cell_of):
    rows = [
        build_summary("operation.full.none.dense.off", recall=none_recall, human_recall=0.10),
        build_summary("operation.full.long.dense.off", recall=long_recall, human_recall=0.10),
    ]
    assert set(decide(rows).conditional) == set(cells(cell_of, *expected))


def test_conditional_fires_for_a_disqualified_combination(build_summary, cell_of):
    rows = [
        build_summary("operation.full.none.dense.off", recall=0.90),
        build_summary("operation.full.long.dense.off", recall=0.89),
        build_summary("operation.full.none.hybrid.off", recall=0.90, checks=(FAILED_CHECK,)),
        build_summary("operation.full.long.hybrid.off", recall=0.80, checks=(FAILED_CHECK,)),
    ]
    assert set(decide(rows).conditional) == {cell_of("operation.full.short.hybrid.off")}


@pytest.mark.parametrize(
    ("cell", "off_decision_set"),
    [
        pytest.param(
            "operation+component.terse.none.dense.off",
            {"recall": 0.99, "tokens": 100.0, "workload": "w-big", "decisive": False},
            id="new-cell-on-w-big",
        ),
        pytest.param(
            "operation.full.none.dense.off",
            {"recall": 0.99, "tokens": 100.0, "condition": "pooled", "decisive": False},
            id="known-cell-in-the-pooled-scope",
        ),
        pytest.param(
            "operation.full.long.dense.off",
            {"recall": 0.50, "decisive": False},
            id="long-breadcrumb-on-small-w-guru-documents",
        ),
        pytest.param(
            "operation.terse.none.dense.off",
            {"checks": (FAILED_CHECK,), "decisive": False},
            id="failed-check-on-small-w-guru-documents",
        ),
        pytest.param(
            "operation.full.none.dense.off",
            {"p95": 0.5, "workload": "w-big", "decisive": False},
            id="slow-dense-retriever-on-w-big",
        ),
        pytest.param(
            "operation+component.terse.none.dense.off",
            {"recall": 0.99, "tokens": 100.0, "stage": "confirmation", "workload": "w-rest"},
            id="confirmation-row-on-w-rest",
        ),
    ],
)
def test_rows_off_the_decision_set_change_no_grid_decision(cell, off_decision_set, build_summary, cell_of):
    rows = [*rows_of(build_summary, WITHIN_MARGIN), build_summary(cell, **off_decision_set)]
    decision = decide(rows)
    assert (decision.ranked, decision.disqualified, decision.conditional) == (
        cells(
            cell_of,
            "operation+component.full.none.dense.off",
            "operation.terse.none.dense.off",
            "operation.full.none.dense.off",
        ),
        (),
        (),
    )
