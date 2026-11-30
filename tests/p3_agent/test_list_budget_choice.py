"""The choice of list budget and division rule (.epf3/spec/p3-agent-card.md, Addendum 1 Behaviour 57, 58 and 59, which
replace Behaviour 12's single choice on W-GURU and W-BIG; ticket #101 criterion 5, ticket #106).

Within each size class (small: at most 100 operations; large: more) the chosen pair is the smallest selectable list
budget, 4k or 8k, whose two rates (gold operations rendered, gold fields visible) are both within 3 points of the best
selectable pair's in that class; when both division rules qualify at it, rank-greedy. 16k is measured and never chosen.
Rates are shares, so 3 points is 0.03 (ledger ruling R3).

Each case starts from a grid in which every pair of both classes has both rates at 0.95, so the best pair in each class
is unambiguous, and lowers the pairs the case names. A lowered rate of 0.80 is 0.15 below the best; 0.925 is 0.025
below (within); 0.915 is 0.035 below (beyond). The choices are read by size class, whatever their order.
"""

import pytest

from p3_agent.stage_3a import Visibility, choose

BUDGETS = (4_000, 8_000, 16_000)
RULES = ("rank-greedy", "equal-split")
CLASSES = ("small", "large")
BEST = (0.95, 0.95)


def grid(changes, base=None):
    """Visibility records for every size class, budget and rule, each pair at the base rates of its class (BEST unless
    base names the class), with each (size class, budget, rule) in changes at the rates given instead."""
    rates = base or {}
    return [
        Visibility(
            size_class=size_class,
            budget=budget,
            rule=rule,
            operations=changes.get((size_class, budget, rule), rates.get(size_class, BEST))[0],
            fields=changes.get((size_class, budget, rule), rates.get(size_class, BEST))[1],
            tasks=40,
            field_tasks=20,
        )
        for size_class in CLASSES
        for budget in BUDGETS
        for rule in RULES
    ]


SMALL_SHORT_AT_4K = {
    ("small", 4_000, "rank-greedy"): (0.80, 0.95),
    ("small", 4_000, "equal-split"): (0.80, 0.95),
}
FOUR_K_RG = (4_000, "rank-greedy")
EIGHT_K_RG = (8_000, "rank-greedy")

CASES = [
    pytest.param(grid({}), FOUR_K_RG, FOUR_K_RG, id="every-pair-qualifies-smallest-budget-and-rank-greedy"),
    pytest.param(grid(SMALL_SHORT_AT_4K), EIGHT_K_RG, FOUR_K_RG, id="4k-short-on-small-operations-large-unaffected"),
    pytest.param(
        grid({("large", 4_000, "rank-greedy"): (0.95, 0.80), ("large", 4_000, "equal-split"): (0.95, 0.80)}),
        FOUR_K_RG,
        EIGHT_K_RG,
        id="4k-short-on-large-fields-small-unaffected",
    ),
    pytest.param(
        grid({("large", 4_000, "rank-greedy"): (0.80, 0.95)}),
        FOUR_K_RG,
        (4_000, "equal-split"),
        id="only-equal-split-qualifies-at-4k-on-large",
    ),
    pytest.param(
        grid({("small", 4_000, "rank-greedy"): (0.925, 0.95), ("small", 4_000, "equal-split"): (0.95, 0.925)}),
        FOUR_K_RG,
        FOUR_K_RG,
        id="0.025-below-the-best-is-within-3-points",
    ),
    pytest.param(
        grid({("small", 4_000, "rank-greedy"): (0.915, 0.95), ("small", 4_000, "equal-split"): (0.95, 0.915)}),
        EIGHT_K_RG,
        FOUR_K_RG,
        id="0.035-below-the-best-is-beyond-3-points",
    ),
    pytest.param(
        grid(
            {
                **{(c, budget, rule): (0.80, 0.80) for c in CLASSES for budget in (4_000, 8_000) for rule in RULES},
                **{(c, 16_000, rule): (0.99, 0.99) for c in CLASSES for rule in RULES},
            }
        ),
        FOUR_K_RG,
        FOUR_K_RG,
        id="16k-far-ahead-never-wins",
    ),
    pytest.param(
        grid({}, base={"large": (0.60, 0.60)}),
        FOUR_K_RG,
        FOUR_K_RG,
        id="best-pair-is-each-classs-own",
    ),
    pytest.param(
        list(reversed(grid(SMALL_SHORT_AT_4K))),
        EIGHT_K_RG,
        FOUR_K_RG,
        id="records-in-reverse-order",
    ),
]


@pytest.mark.parametrize(("visibility", "small", "large"), CASES)
def test_choice_per_size_class_is_the_smallest_selectable_budget_within_3_points_of_the_class_best(
    visibility, small, large
):
    chosen = {choice.size_class: (choice.budget, choice.rule) for choice in choose(visibility)}
    assert chosen == {"small": small, "large": large}
