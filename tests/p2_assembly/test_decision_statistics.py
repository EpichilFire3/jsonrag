"""The decision rule's statistics (.spec/p2-assembly-card.md, Behaviour 23, Addendum 8 requirement 74).

The sign-flip test is exact and two-sided, as phase 0's was: it enumerates the signs of the paired differences, which
for differences of -1, 0 and 1 is a binomial test on the non-zero pairs. With L losses and G gains its p is
2 * P(X <= min(L, G)) for X ~ Bin(L + G, 1/2), capped at 1, and zero differences do not count. With no non-zero pair
every sign assignment is as extreme as the one observed, so p is 1. Holm is step-down with its adjusted p values kept
monotone: sorted ascending, the i-th of m is multiplied by m - i + 1, capped at 1, and never falls below the one
before it; each adjusted value is returned in its input position. Any bootstrap interval is the percentile bounds of
the resampled net task counts, seeded from the contrast's own identity, so a contrast reruns alone to the same numbers;
when every difference is the same, every resample sums to the same count.

Every expected value here is derived by hand from those definitions: 16 losses and 4 gains give
2 * (1 + 20 + 190 + 1140 + 4845) / 2^20 = 1549 / 131072.
"""

import numpy as np
import pytest

from p2_assembly.decision import bootstrap_sums, compute_sign_flip_p, correct_holm

SIGN_FLIP_CASES = [
    pytest.param([0] * 10, 1.0, id="no-non-zero-pair"),
    pytest.param([-1] * 6, 0.03125, id="six-losses"),
    pytest.param([-1] * 5, 0.0625, id="five-losses"),
    pytest.param([-1] * 6 + [0] * 20, 0.03125, id="six-losses-among-zeros"),
    pytest.param([-1, 1], 1.0, id="one-loss-one-gain"),
    pytest.param([1, 1, 1, -1], 0.625, id="three-gains-one-loss"),
    pytest.param([-1] * 16 + [1] * 4, 0.01181793212890625, id="sixteen-losses-four-gains"),
    pytest.param([1] * 16 + [-1] * 4 + [0] * 7, 0.01181793212890625, id="sixteen-gains-four-losses-among-zeros"),
]

HOLM_CASES = [
    pytest.param([0.02], [0.02], id="one-p"),
    pytest.param([0.004, 1.0, 1.0, 1.0, 1.0], [0.02, 1.0, 1.0, 1.0, 1.0], id="one-small-p-of-five"),
    pytest.param([0.03, 0.01], [0.03, 0.02], id="input-order-kept"),
    pytest.param([0.01, 0.04, 0.03], [0.03, 0.06, 0.06], id="later-p-raised-to-stay-monotone"),
    pytest.param([0.01, 0.01], [0.02, 0.02], id="tied-p"),
    pytest.param([0.5, 0.6], [1.0, 1.0], id="capped-at-1"),
]

CONSTANT_DIFFERENCES = [
    pytest.param([0] * 10, (0.0, 0.0), id="ten-zeros"),
    pytest.param([-1] * 10, (-10.0, -10.0), id="ten-losses"),
    pytest.param([1] * 3, (3.0, 3.0), id="three-gains"),
]


@pytest.mark.parametrize(("diffs", "p"), SIGN_FLIP_CASES)
def test_sign_flip_p_is_the_exact_two_sided_p_of_the_non_zero_pairs(diffs, p):
    assert compute_sign_flip_p(np.array(diffs)) == pytest.approx(p)


@pytest.mark.parametrize(("p_values", "adjusted"), HOLM_CASES)
def test_holm_adjusts_step_down_and_keeps_p_monotone(p_values, adjusted):
    assert correct_holm(p_values) == pytest.approx(adjusted)


@pytest.mark.parametrize(("diffs", "bounds"), CONSTANT_DIFFERENCES)
def test_bootstrap_sums_of_constant_differences_are_their_sum(diffs, bounds):
    assert bootstrap_sums(np.array(diffs), "deepseek request validity inline-stub + pretty") == pytest.approx(bounds)


def test_bootstrap_sums_rerun_on_one_contrast_give_the_same_bounds():
    diffs = np.array([-1] * 12 + [1] * 5 + [0] * 83)
    identity = "gemma factual accuracy budgeted-1k + minified"
    first = bootstrap_sums(diffs, identity)
    again = bootstrap_sums(diffs, identity)
    assert again == first
