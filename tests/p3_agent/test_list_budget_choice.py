"""The choice of list budget and division rule (.epf3/spec/p3-agent-card.md, Behaviour 12; ticket #101 criterion 5).

A list budget qualifies when, on both W-GURU and W-BIG, both rates (gold operations rendered, gold fields visible) are
within 3 points of the best pair's. The chosen pair is the smallest qualifying budget; when both division rules qualify
at it, rank-greedy. W-REST decides nothing. Rates are shares, so 3 points is 0.03 (ledger ruling R3).

Each case starts from a grid in which every pair on W-GURU and W-BIG has both rates at 0.95, so the best pair on each
workload is unambiguous, and lowers the pairs the case names. A lowered rate of 0.80 is 0.15 below the best; 0.925 is
0.025 below (within); 0.915 is 0.035 below (beyond).
"""

import pytest

from p3_agent.stage_3a import Visibility, choose

BUDGETS = (4_000, 8_000, 16_000)
RULES = ("rank-greedy", "equal-split")
BEST = (0.95, 0.95)


def grid(changes, workloads=("w-guru", "w-big"), base=None):
    """Visibility records for every workload, budget and rule given, each pair at the base rates of its workload
    (BEST unless base names the workload), with each (workload, budget, rule) in changes at the rates given instead."""
    rates = base or {}
    return [
        Visibility(
            workload=workload,
            budget=budget,
            rule=rule,
            operations=changes.get((workload, budget, rule), rates.get(workload, BEST))[0],
            fields=changes.get((workload, budget, rule), rates.get(workload, BEST))[1],
            tasks=40,
            field_tasks=20,
        )
        for workload in workloads
        for budget in BUDGETS
        for rule in RULES
    ]


BOTH_RULES_LOW_ON_W_BIG_AT_4K = {
    ("w-big", 4_000, "rank-greedy"): (0.80, 0.95),
    ("w-big", 4_000, "equal-split"): (0.80, 0.95),
}

CASES = [
    pytest.param(grid({}), 4_000, "rank-greedy", id="every-pair-qualifies-smallest-budget-and-rank-greedy"),
    pytest.param(grid(BOTH_RULES_LOW_ON_W_BIG_AT_4K), 8_000, "rank-greedy", id="4k-short-on-w-big-operations"),
    pytest.param(
        grid({("w-guru", 4_000, "rank-greedy"): (0.95, 0.80), ("w-guru", 4_000, "equal-split"): (0.95, 0.80)}),
        8_000,
        "rank-greedy",
        id="4k-short-on-w-guru-fields",
    ),
    pytest.param(
        grid(
            {
                **BOTH_RULES_LOW_ON_W_BIG_AT_4K,
                ("w-guru", 8_000, "rank-greedy"): (0.80, 0.95),
                ("w-guru", 8_000, "equal-split"): (0.80, 0.95),
            }
        ),
        16_000,
        "rank-greedy",
        id="4k-qualifies-on-w-guru-only-8k-on-w-big-only",
    ),
    pytest.param(
        grid({("w-big", 4_000, "rank-greedy"): (0.80, 0.95)}),
        4_000,
        "equal-split",
        id="only-equal-split-qualifies-at-4k",
    ),
    pytest.param(
        grid({("w-guru", 4_000, "equal-split"): (0.80, 0.80)}),
        4_000,
        "rank-greedy",
        id="only-rank-greedy-qualifies-at-4k",
    ),
    pytest.param(
        grid({("w-big", 4_000, "rank-greedy"): (0.925, 0.95), ("w-big", 4_000, "equal-split"): (0.95, 0.925)}),
        4_000,
        "rank-greedy",
        id="0.025-below-the-best-is-within-3-points",
    ),
    pytest.param(
        grid({("w-big", 4_000, "rank-greedy"): (0.915, 0.95), ("w-big", 4_000, "equal-split"): (0.95, 0.915)}),
        8_000,
        "rank-greedy",
        id="0.035-below-the-best-is-beyond-3-points",
    ),
    pytest.param(
        grid(
            {("w-rest", 4_000, "rank-greedy"): (0.10, 0.10), ("w-rest", 4_000, "equal-split"): (0.10, 0.10)},
            workloads=("w-guru", "w-big", "w-rest"),
        ),
        4_000,
        "rank-greedy",
        id="w-rest-decides-nothing",
    ),
    pytest.param(
        grid({}, base={"w-big": (0.60, 0.60)}),
        4_000,
        "rank-greedy",
        id="best-pair-is-each-workloads-own",
    ),
    pytest.param(
        list(reversed(grid(BOTH_RULES_LOW_ON_W_BIG_AT_4K))),
        8_000,
        "rank-greedy",
        id="records-in-reverse-order",
    ),
]


@pytest.mark.parametrize(("visibility", "budget", "rule"), CASES)
def test_choice_is_the_smallest_list_budget_qualifying_on_w_guru_and_w_big(visibility, budget, rule):
    choice = choose(visibility)
    assert (choice.budget, choice.rule) == (budget, rule)
