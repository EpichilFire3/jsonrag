"""The confirmation clause and the breadcrumb fallback on W-REST and W-SOC (.spec/p1-retrieval-build.md,
Behaviour 9; ticket #30, criteria 7 and 8; orchestrator rulings R25 a and b). Each carried
configuration is judged against the control cell and operation + full + dense on recall@10: it beats
or ties within the 3-point margin (exactly 3 points a tie), or it loses. Where the rule's order of the
two carried configurations flips on a confirmation workload, both stay carried and the flip is
reported. A carried configuration none of whose H levels beats or ties its H = none twin falls back
to H none for the dense text; without the twin in the confirmation runs the fallback is not judged.

The grid carries C1 = operation+component.full.long.dense.off first and C2 =
operation.terse.none.dense.off second (recall per 1k 3.0 and 2.5); neither is the control cell nor
operation + full + dense. Confirmation rows are decisive rows of stage "confirmation".
"""

import pytest

from p1_retrieval.decision import COMPARATOR, CONTROL, confirm, decide

C1 = "operation+component.full.long.dense.off"
C2 = "operation.terse.none.dense.off"
C1_TWIN = "operation+component.full.none.dense.off"
C1_LEVELS = ("operation+component", "full", "dense", "off")


def grid_rows(build_summary):
    return [
        build_summary(C1, recall=0.90, tokens=300.0),
        build_summary(C2, recall=0.89, tokens=356.0),
        build_summary(CONTROL, recall=0.80, tokens=400.0),
        build_summary(COMPARATOR, recall=0.85, tokens=500.0),
    ]


def confirmation_rows(build_summary, workload, measures):
    """One confirmation row per (cell, measures) pair on the workload."""
    return [build_summary(cell, stage="confirmation", workload=workload, **fields) for cell, fields in measures]


def flat_rows(build_summary, recalls):
    """Confirmation rows for C1, C2, the control and operation + full + dense on both workloads, every
    cell at the same recall per 1k, with the recall@10 given per (workload, cell)."""
    return [
        build_summary(cell, stage="confirmation", workload=workload, recall=recall, tokens=1000.0 * recall)
        for (workload, cell), recall in recalls.items()
    ]


def levels_of(cells):
    return {(cell.partition, cell.embedded_text, cell.retriever, cell.filter) for cell in cells}


def judged(confirmation):
    return {
        (comparison.workload, comparison.cell, comparison.versus): comparison for comparison in confirmation.comparisons
    }


# W-REST: C1 loses to the control by 6 points and ties operation + full + dense 1 point down; C2 loses
# to both. W-SOC: C1 beats the control by 5 points and ties operation + full + dense 2 points down; C2
# beats both. On W-SOC C2 leads C1 on recall@10, recall per 1k and human recall@5: the order flips.
W_REST = [
    (C1, {"recall": 0.80, "tokens": 300.0, "human_recall": 0.30}),
    (C2, {"recall": 0.70, "tokens": 300.0, "human_recall": 0.30}),
    (CONTROL, {"recall": 0.86}),
    (COMPARATOR, {"recall": 0.81}),
]
W_SOC = [
    (C1, {"recall": 0.60, "tokens": 300.0, "human_recall": 0.30}),
    (C2, {"recall": 0.75, "tokens": 250.0, "human_recall": 0.50}),
    (CONTROL, {"recall": 0.55}),
    (COMPARATOR, {"recall": 0.62}),
]


def confirmed(build_summary, w_rest=W_REST, w_soc=W_SOC, extra=()):
    decision = decide(grid_rows(build_summary))
    rows = [
        *confirmation_rows(build_summary, "w-rest", w_rest),
        *confirmation_rows(build_summary, "w-soc", w_soc),
        *extra,
    ]
    return confirm(decision, rows)


def test_confirmation_judges_each_carried_configuration_against_both_comparators(build_summary, cell_of):
    confirmation = confirmed(build_summary)
    c1, c2 = cell_of(C1), cell_of(C2)
    assert {
        (workload, cell, versus, comparison.outcome)
        for (workload, cell, versus), comparison in judged(confirmation).items()
    } == {
        ("w-rest", c1, CONTROL, "loses"),
        ("w-rest", c1, COMPARATOR, "ties"),
        ("w-rest", c2, CONTROL, "loses"),
        ("w-rest", c2, COMPARATOR, "loses"),
        ("w-soc", c1, CONTROL, "beats"),
        ("w-soc", c1, COMPARATOR, "ties"),
        ("w-soc", c2, CONTROL, "beats"),
        ("w-soc", c2, COMPARATOR, "beats"),
    }


def test_comparison_reports_both_recalls(build_summary, cell_of):
    comparison = judged(confirmed(build_summary))[("w-rest", cell_of(C1), CONTROL)]
    assert (comparison.recall, comparison.versus_recall) == pytest.approx((0.80, 0.86))


@pytest.mark.parametrize(
    ("carried_recall", "control_recall", "outcome"),
    [
        pytest.param(0.22, 0.25, "ties", id="exactly-3-points-below"),
        pytest.param(0.2199, 0.25, "loses", id="just-over-3-points-below"),
        pytest.param(0.25, 0.22, "ties", id="exactly-3-points-above"),
        pytest.param(0.2501, 0.22, "beats", id="just-over-3-points-above"),
        pytest.param(0.80, 0.80, "ties", id="equal"),
    ],
)
def test_comparison_outcome_at_the_margin(carried_recall, control_recall, outcome, build_summary, cell_of):
    recalls = {
        ("w-rest", C1): carried_recall,
        ("w-rest", C2): 0.80,
        ("w-rest", CONTROL): control_recall,
        ("w-rest", COMPARATOR): 0.80,
        ("w-soc", C1): 0.80,
        ("w-soc", C2): 0.80,
        ("w-soc", CONTROL): 0.80,
        ("w-soc", COMPARATOR): 0.80,
    }
    confirmation = confirm(decide(grid_rows(build_summary)), flat_rows(build_summary, recalls))
    assert judged(confirmation)[("w-rest", cell_of(C1), CONTROL)].outcome == outcome


@pytest.mark.parametrize(
    ("c2_on_w_soc", "flips"),
    [
        pytest.param({"recall": 0.75, "tokens": 250.0, "human_recall": 0.50}, ("w-soc",), id="c2-leads-on-w-soc"),
        pytest.param({"recall": 0.55, "tokens": 300.0, "human_recall": 0.20}, (), id="c1-leads-on-both"),
    ],
)
def test_order_flip_on_a_confirmation_workload_is_reported(c2_on_w_soc, flips, build_summary):
    w_soc = [(C1, {"recall": 0.60, "tokens": 300.0, "human_recall": 0.30}), (C2, c2_on_w_soc), *W_SOC[2:]]
    assert confirmed(build_summary, w_soc=w_soc).flips == flips


def twin_rows(build_summary, rest_recall, soc_recall):
    return [
        build_summary(C1_TWIN, stage="confirmation", workload="w-rest", recall=rest_recall, tokens=300.0),
        build_summary(C1_TWIN, stage="confirmation", workload="w-soc", recall=soc_recall, tokens=300.0),
    ]


# C1 (H = long) has recall@10 0.80 on W-REST and 0.60 on W-SOC.
@pytest.mark.parametrize(
    ("twin_rest", "twin_soc", "falls_back"),
    [
        pytest.param(0.86, 0.70, {C1_LEVELS}, id="long-loses-on-both"),
        pytest.param(0.86, 0.61, {C1_LEVELS}, id="long-loses-on-w-rest-only"),
        pytest.param(0.81, 0.61, set(), id="long-ties-on-both"),
        pytest.param(0.70, 0.50, set(), id="long-beats-on-both"),
    ],
)
def test_breadcrumb_fallback_sets_none_where_no_h_level_beats_or_ties_it(
    twin_rest, twin_soc, falls_back, build_summary
):
    confirmation = confirmed(build_summary, extra=twin_rows(build_summary, twin_rest, twin_soc))
    assert levels_of(confirmation.fallback) == falls_back


def test_breadcrumb_fallback_compares_the_carried_h_level_with_its_none_twin(build_summary, cell_of):
    confirmation = confirmed(build_summary, extra=twin_rows(build_summary, 0.86, 0.70))
    assert {
        (comparison.workload, comparison.cell, comparison.versus, comparison.outcome)
        for comparison in confirmation.breadcrumb
    } == {
        ("w-rest", cell_of(C1), cell_of(C1_TWIN), "loses"),
        ("w-soc", cell_of(C1), cell_of(C1_TWIN), "loses"),
    }


def test_breadcrumb_fallback_without_a_none_twin_is_not_judged(build_summary):
    confirmation = confirmed(build_summary)
    assert levels_of(confirmation.unjudged) == {C1_LEVELS}


def test_breadcrumb_fallback_without_a_none_twin_does_not_fire(build_summary):
    confirmation = confirmed(build_summary)
    assert confirmation.fallback == ()
