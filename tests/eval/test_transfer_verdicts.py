"""The rules the Postman transfer report judges by, and the paired comparison they read (generalization spec, Behaviour 29
and 33; ticket criteria 1 and 2).

Behaviour 29: the derived mapping passes when its recall@10 is not clearly worse than the hand-written reference's, at a
3-point margin. Behaviour 33 re-tests OpenAPI findings: a finding that "X does not help" held when X is not more than 3
points above, and a view number moves only when another number is at least 3 points above. Recall is a share of the gold
requests, so 3 points is a difference of 0.03 (ledger ruling).

No source gives the verdicts' words, only the rules' names (`pass`, `no-help`, `moves`), so each test reads whether two
differences get the same verdict or different ones (ledger ruling).
"""

import pytest

from jsonrag_eval.postman_transfer import compare, judge


@pytest.mark.parametrize(
    "difference",
    [
        pytest.param(-0.03, id="three-points-below"),
        pytest.param(0.10, id="ten-points-better"),
    ],
)
def test_pass_rule_gives_the_no_difference_verdict_up_to_three_points_below(difference):
    assert judge("pass", difference) == judge("pass", 0.0)


@pytest.mark.parametrize(
    "difference",
    [
        pytest.param(-0.04, id="four-points-below"),
        pytest.param(-0.20, id="twenty-points-below"),
    ],
)
def test_pass_rule_gives_another_verdict_past_three_points_below(difference):
    assert judge("pass", difference) != judge("pass", 0.0)


@pytest.mark.parametrize(
    "difference",
    [
        pytest.param(0.03, id="three-points-above"),
        pytest.param(-0.10, id="ten-points-worse"),
    ],
)
def test_no_help_rule_gives_the_no_difference_verdict_up_to_three_points_above(difference):
    assert judge("no-help", difference) == judge("no-help", 0.0)


@pytest.mark.parametrize(
    "difference",
    [
        pytest.param(0.04, id="four-points-above"),
        pytest.param(0.20, id="twenty-points-above"),
    ],
)
def test_no_help_rule_gives_another_verdict_past_three_points_above(difference):
    assert judge("no-help", difference) != judge("no-help", 0.0)


@pytest.mark.parametrize(
    "difference",
    [
        pytest.param(0.03, id="three-points-above"),
        pytest.param(0.25, id="twenty-five-points-above"),
    ],
)
def test_moves_rule_gives_the_clear_gain_verdict_from_three_points_above(difference):
    assert judge("moves", difference) == judge("moves", 0.10)


@pytest.mark.parametrize(
    "difference",
    [
        pytest.param(0.02, id="two-points-above"),
        pytest.param(0.0, id="no-difference"),
        pytest.param(-0.10, id="ten-points-below"),
    ],
)
def test_moves_rule_gives_another_verdict_below_three_points_above(difference):
    assert judge("moves", difference) != judge("moves", 0.10)


def test_difference_is_the_first_mean_recall_less_the_second():
    # Means 0.75 and 0.5.
    first = {"pm-001": 1.0, "pm-002": 1.0, "pm-003": 0.5, "pm-004": 0.5}
    second = {"pm-001": 0.5, "pm-002": 1.0, "pm-003": 0.5, "pm-004": 0.0}
    difference, _, _ = compare(first, second)
    assert difference == pytest.approx(0.25)


def test_queries_are_paired_by_id_not_by_position():
    # The same recalls listed in another order: every paired difference is 0, so the interval is a point.
    first = {"pm-001": 1.0, "pm-002": 0.0}
    second = {"pm-002": 0.0, "pm-001": 1.0}
    assert compare(first, second) == pytest.approx((0.0, 0.0, 0.0))


def test_interval_collapses_when_every_paired_difference_is_equal():
    # Every query is 0.25 better in the first arm, so every pairwise resample has a mean difference of 0.25.
    first = {"pm-001": 0.75, "pm-002": 0.5, "pm-003": 1.0}
    second = {"pm-001": 0.5, "pm-002": 0.25, "pm-003": 0.75}
    assert compare(first, second) == pytest.approx((0.25, 0.25, 0.25))
