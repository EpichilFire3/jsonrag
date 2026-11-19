"""The statistics of one group of lists in the list cost table (.spec/p2-assembly-card.md, Behaviour 10; Failure and
edge behaviour 31; requirement 78; ticket #63 criteria 1 and 2).

summarise_lists gives, for a group of lists, the mean and p95 of their total tokens and the share above 4,000 and
above 8,000 tokens, as table fields in that order. A list is "above" a threshold when its total is greater than it. A
list holding a render with no text (over the node cap or a library failure) fits no budget, so the shares count it
above every threshold; it has no token count, so the mean and p95 leave it out. When every list has no text, mean and
p95 are empty fields and the shares are real; a group of no list gives four empty fields. Means and p95s are whole
numbers ("%.0f"), shares carry 4 decimals. Whether a list is short does not change its place in a group's statistics
(requirement 78: a short list is summed as it is), so every list here is marked full-length unless a case says so.

p95 is asserted only over a single token count, which is its own p95 whatever method is used; the spec states no p95
method.
"""

import pytest

from p2_assembly.list_cost import ListSum, summarise_lists


@pytest.mark.parametrize(
    ("lists", "fields"),
    [
        pytest.param([], ["", "", "", ""], id="no-list-gives-empty-fields"),
        pytest.param([ListSum(3000, False)], ["3000", "3000", "0.0000", "0.0000"], id="one-list-below-both"),
        pytest.param([ListSum(4000, False)], ["4000", "4000", "0.0000", "0.0000"], id="exactly-4000-is-not-above"),
        pytest.param([ListSum(4001, False)], ["4001", "4001", "1.0000", "0.0000"], id="4001-is-above-4000"),
        pytest.param([ListSum(8000, False)], ["8000", "8000", "1.0000", "0.0000"], id="exactly-8000-is-not-above"),
        pytest.param([ListSum(8001, False)], ["8001", "8001", "1.0000", "1.0000"], id="8001-is-above-both"),
        pytest.param([ListSum(None, False)], ["", "", "1.0000", "1.0000"], id="only-no-text-list-real-shares"),
        pytest.param(
            [ListSum(3000, False), ListSum(None, False)],
            ["3000", "3000", "0.5000", "0.5000"],
            id="no-text-list-above-both-left-out-of-mean",
        ),
        pytest.param(
            [ListSum(5000, False), ListSum(None, True)],
            ["5000", "5000", "1.0000", "0.5000"],
            id="short-no-text-list-above-both",
        ),
    ],
)
def test_list_statistics_of_a_group_whose_token_counts_are_one_value(lists, fields):
    assert summarise_lists(lists) == fields


@pytest.mark.parametrize(
    ("lists", "mean_and_shares"),
    [
        pytest.param(
            [ListSum(1000, False), ListSum(2000, True), ListSum(6000, False)],
            ["3000", "0.3333", "0.0000"],
            id="short-list-summed-as-it-is",
        ),
        pytest.param(
            [ListSum(1000, False), ListSum(9000, False), ListSum(None, False), ListSum(5000, False)],
            ["5000", "0.7500", "0.5000"],
            id="no-text-list-in-shares-not-in-mean",
        ),
    ],
)
def test_list_statistics_mean_and_shares_of_a_group(lists, mean_and_shares):
    mean, _, above_4000, above_8000 = summarise_lists(lists)
    assert [mean, above_4000, above_8000] == mean_and_shares
