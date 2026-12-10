"""The query-aware card check (spec item 23): it records how often the block holds the gold count or list (over the
tuning set's counting and listing questions) and how often adding the block pushes a gold part out (over all tuning
questions). It passes when the first share is at least 30% and the second at most 2%.

A share is read as a fraction of one. `is_held` says whether a block states the gold: a number as a number of its own,
a text or each text of a list as written. The blocks are the spec's own examples (item 6).
"""

import pytest

from jsonrag_eval.query_card_check import QueryCardCheck, is_held


def test_check_records_both_shares():
    check = QueryCardCheck(counting_listing=40, held=12, questions=200, pushed_out=3)
    assert (check.held_share, check.pushed_share) == (pytest.approx(0.3), pytest.approx(0.015))


@pytest.mark.parametrize(
    ("counting_listing", "held", "questions", "pushed_out", "passed"),
    [
        pytest.param(100, 30, 100, 2, True, id="at-both-bounds"),
        pytest.param(100, 29, 100, 2, False, id="held-one-below-30-percent"),
        pytest.param(100, 30, 100, 3, False, id="pushed-out-one-over-2-percent"),
        pytest.param(10, 10, 50, 0, True, id="well-inside-both"),
    ],
)
def test_check_passes_at_30_percent_held_and_2_percent_pushed_out(
    counting_listing, held, questions, pushed_out, passed
):
    check = QueryCardCheck(counting_listing=counting_listing, held=held, questions=questions, pushed_out=pushed_out)
    assert check.passed is passed


@pytest.mark.parametrize(
    ("answer", "block", "held"),
    [
        pytest.param(12, "features with scalerank 3: 12", True, id="number-of-its-own"),
        pytest.param(12, "features with scalerank 3: 123", False, id="digits-of-a-larger-number"),
        pytest.param(["SHA-1", "SHA-256"], "distinct hashes[].alg: SHA-1, SHA-256", True, id="each-text-of-a-list"),
        pytest.param(
            ["SHA-1", "SHA-512"], "distinct hashes[].alg: SHA-1, SHA-256", False, id="one-text-of-a-list-missing"
        ),
        pytest.param("SHA-256", "distinct hashes[].alg: SHA-1, SHA-256", True, id="text-as-written"),
    ],
)
def test_block_holds_the_gold_only_as_stated(answer, block, held):
    assert is_held(answer, block) is held
