"""The counts and the report of a factual selection with a reference depth short of 50 eligible tasks
(.spec/p2-assembly-card.md, Behaviour 14, Failure 33; ticket #61 criterion 4).

If a reference depth has fewer than 50 eligible factual tasks, the shortfall is filled from the other depths and
the count per depth is reported; the report also says how far a depth fell short. FactualSelection is a frozen
dataclass, so these tests build one by hand and drive counts() and report() with it.

The hand selection holds 150 tasks: depth 1 has only 23 eligible and takes all of them, 27 short of 50, and the
shortfall is filled from depth 0 (64 tasks of 212 eligible) and depth 2 (63 of 175). No hand-built task is deeper
than 2, so the counts do not depend on how a deeper depth is folded. The report's wording is not specified, so a
count is asserted as a whole number standing alone in the report. Every task asks the same kind with the same
answer, and every name and pointer is spelt in letters, so none of 64, 23, 63 or 27 can appear by accident
through the counts by kind or by answer. Depth 1's count equals its eligible count, as it must when a depth is
short; depths 0 and 2 tell a reported count from a reported eligible count.

Only a depth below 50 falls short. Depths 0 and 2 hold 64 and 63 after the fill, 14 and 13 above 50, and neither
number appears in the report unless a depth above 50 is reported with a shortfall (as 50 - 64 = -14, or as 14).
"""

import re

import pytest

from p2_assembly.factual_tasks import FactualSelection, FactualTask, report

DIGIT_LETTERS = "abcdefghij"


def spell(number):
    """A whole number spelt with one letter per digit, so a name built from it holds no digit."""
    return "".join(DIGIT_LETTERS[int(digit)] for digit in str(number))


def required_field_task(depth, index):
    """A task asking whether a field is required, on an operation of its own, answered True."""
    name = spell(depth * 1000 + index)
    logical = f"/paths/~1{name}/post/requestBody/content/application~1json/schema/properties/label"
    return FactualTask(
        doc="atlas.yaml",
        operation=f"atlas.yaml#/paths/~1{name}/post",
        kind="required",
        logical=logical,
        physical=f"/components/schemas/{name}/properties/label",
        subject=None,
        depth=depth,
        answer=True,
        question=f"Is the field at {logical} required?",
    )


SHORT_TASKS = [
    *(required_field_task(0, index) for index in range(64)),
    *(required_field_task(1, index) for index in range(23)),
    *(required_field_task(2, index) for index in range(63)),
]

DEPTH_COUNTS = [
    pytest.param(64, id="depth-0"),
    pytest.param(23, id="depth-1"),
    pytest.param(63, id="depth-2"),
]


DEPTH_EXCESSES = [
    pytest.param(14, id="depth-0-holds-64"),
    pytest.param(13, id="depth-2-holds-63"),
]


@pytest.fixture
def short_selection():
    """150 tasks with depth 1 short: 64, 23 and 63 at depths 0, 1 and 2."""
    return FactualSelection(seed=20261109, eligible={0: 212, 1: 23, 2: 175}, tasks=list(SHORT_TASKS))


def test_counts_are_the_selection_own_tasks_at_each_depth(short_selection):
    assert short_selection.counts() == {0: 64, 1: 23, 2: 63}


@pytest.mark.parametrize("count", DEPTH_COUNTS)
def test_report_names_the_count_at_each_depth(count, short_selection):
    text = report(short_selection, [])
    assert re.search(rf"(?<!\d){count}(?!\d)", text) is not None


def test_report_names_how_far_a_depth_fell_short(short_selection):
    text = report(short_selection, [])
    assert re.search(r"(?<!\d)27(?!\d)", text) is not None


@pytest.mark.parametrize("excess", DEPTH_EXCESSES)
def test_report_names_no_shortfall_for_a_depth_holding_more_than_50(excess, short_selection):
    text = report(short_selection, [])
    assert re.search(rf"(?<!\d){excess}(?!\d)", text) is None


def test_counts_of_an_empty_selection_name_every_depth_with_0():
    empty = FactualSelection(seed=20261109, eligible={0: 0, 1: 0, 2: 0}, tasks=[])
    assert empty.counts() == {0: 0, 1: 0, 2: 0}


def test_report_of_an_empty_selection_names_a_shortfall_of_50():
    empty = FactualSelection(seed=20261109, eligible={0: 0, 1: 0, 2: 0}, tasks=[])
    text = report(empty, [])
    assert re.search(r"(?<!\d)50(?!\d)", text) is not None
