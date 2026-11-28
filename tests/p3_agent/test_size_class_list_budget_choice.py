"""The choice of list budget and division rule per size class (.epf3/spec/p3-agent-card.md, Addendum 1 Behaviour 57,
58 and 59, Failure 66).

Stage 3a measures both visibility rates at 4k, 8k and 16k under both division rules, but only 4k and 8k can be
selected. The list budget is chosen per size class (small: at most 100 operations; large: more). Within each class the
chosen pair is the smallest selectable list budget whose two rates are both within 3 points of the best selectable pair's
rates in that class; when both division rules qualify at that budget, rank-greedy. A class with no P3 task falls back to
8k with rank-greedy, recorded as a fallback. Rates are shares, so 3 points is 0.03 (ledger ruling R3). The choices come
in no stated order and are read by size class (ledger ruling R14).

Each case starts from a grid in which every pair of both classes has both rates at 0.95 and lowers or raises the pairs
the case names. A lowered rate of 0.80 is 0.15 below the best; 0.925 is 0.025 below (within); 0.915 is 0.035 below
(beyond).
"""

import pytest

from p3_agent.stage_3a import Visibility, choose

BUDGETS = (4_000, 8_000, 16_000)
RULES = ("rank-greedy", "equal-split")
BEST = (0.95, 0.95)


def grid(changes, size_classes=("small", "large"), base=None):
    """Visibility records for every size class, budget and rule given, each pair at the base rates of its class (BEST
    unless base names the class), with each (size class, budget, rule) in changes at the rates given instead."""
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
        for size_class in size_classes
        for budget in BUDGETS
        for rule in RULES
    ]


def by_size_class(choices):
    """Each choice's budget, rule and fallback flag, by its size class."""
    return {choice.size_class: (choice.budget, choice.rule, choice.is_fallback) for choice in choices}


SMALL_4K_SHORT_ON_OPERATIONS = {
    ("small", 4_000, "rank-greedy"): (0.80, 0.95),
    ("small", 4_000, "equal-split"): (0.80, 0.95),
}

CASES = [
    pytest.param(grid({}), 4_000, "rank-greedy", id="every-pair-qualifies-smallest-budget-and-rank-greedy"),
    pytest.param(grid(SMALL_4K_SHORT_ON_OPERATIONS), 8_000, "rank-greedy", id="4k-short-on-operations-under-both-rules"),
    pytest.param(
        grid({("small", 4_000, "rank-greedy"): (0.95, 0.80), ("small", 4_000, "equal-split"): (0.95, 0.80)}),
        8_000,
        "rank-greedy",
        id="4k-short-on-fields-under-both-rules",
    ),
    pytest.param(
        grid({("small", 4_000, "rank-greedy"): (0.80, 0.95)}),
        4_000,
        "equal-split",
        id="only-equal-split-qualifies-at-4k",
    ),
    pytest.param(
        grid({("small", 8_000, "equal-split"): (0.95, 0.95)}, base={"small": (0.80, 0.80)}),
        8_000,
        "equal-split",
        id="best-pair-is-8k-equal-split-and-only-it-qualifies",
    ),
    pytest.param(
        grid({("small", 4_000, "rank-greedy"): (0.925, 0.95), ("small", 4_000, "equal-split"): (0.95, 0.925)}),
        4_000,
        "rank-greedy",
        id="0.025-below-the-best-is-within-3-points",
    ),
    pytest.param(
        grid({("small", 4_000, "rank-greedy"): (0.915, 0.95), ("small", 4_000, "equal-split"): (0.95, 0.915)}),
        8_000,
        "rank-greedy",
        id="0.035-below-the-best-is-beyond-3-points",
    ),
    pytest.param(
        grid(
            {("small", 16_000, "rank-greedy"): (1.0, 1.0), ("small", 16_000, "equal-split"): (1.0, 1.0)},
            base={"small": (0.60, 0.60)},
        ),
        4_000,
        "rank-greedy",
        id="16k-far-ahead-never-wins",
    ),
    pytest.param(
        grid(
            {
                ("small", 4_000, "rank-greedy"): (0.50, 0.50),
                ("small", 4_000, "equal-split"): (0.50, 0.50),
                ("small", 8_000, "rank-greedy"): (0.90, 0.90),
                ("small", 8_000, "equal-split"): (0.90, 0.90),
                ("small", 16_000, "rank-greedy"): (1.0, 1.0),
                ("small", 16_000, "equal-split"): (1.0, 1.0),
            }
        ),
        8_000,
        "rank-greedy",
        id="16k-ahead-of-the-best-selectable-pair-never-wins",
    ),
    pytest.param(
        grid({}, base={"small": (0.60, 0.60)}),
        4_000,
        "rank-greedy",
        id="each-class-measured-against-its-own-best",
    ),
    pytest.param(
        list(reversed(grid(SMALL_4K_SHORT_ON_OPERATIONS))),
        8_000,
        "rank-greedy",
        id="records-in-reverse-order",
    ),
]


@pytest.mark.parametrize(("visibility", "budget", "rule"), CASES)
def test_choice_is_the_smallest_selectable_budget_within_3_points_of_the_class_best(visibility, budget, rule):
    small = by_size_class(choose(visibility))["small"]
    assert small[:2] == (budget, rule)


def test_each_size_class_gets_its_own_list_budget_and_rule():
    # The large class is short at 4k under both rules; the small class is not.
    visibility = grid({("large", 4_000, "rank-greedy"): (0.80, 0.95), ("large", 4_000, "equal-split"): (0.80, 0.95)})
    assert by_size_class(choose(visibility)) == {
        "small": (4_000, "rank-greedy", False),
        "large": (8_000, "rank-greedy", False),
    }


def test_choose_gives_one_choice_per_size_class():
    assert sorted(choice.size_class for choice in choose(grid({}))) == ["large", "small"]


@pytest.mark.parametrize(
    ("visibility", "unmeasured"),
    [
        # The small class chooses 4k here, so a fallback copied from it would show.
        pytest.param(grid({}, size_classes=("small",)), "large", id="large-class-unmeasured"),
        pytest.param(grid({}, size_classes=("large",)), "small", id="small-class-unmeasured"),
        pytest.param([], "small", id="nothing-measured"),
    ],
)
def test_size_class_with_nothing_measured_falls_back_to_8k_rank_greedy(visibility, unmeasured):
    assert by_size_class(choose(visibility))[unmeasured] == (8_000, "rank-greedy", True)
