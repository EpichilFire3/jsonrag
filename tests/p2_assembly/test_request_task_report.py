"""The counts and the report of a request-task selection whose own count differs from the card's
(.spec/p2-assembly-card.md, Behaviour 13, Addendum 1 Behaviour 42, Failure 33; ticket #60 criterion 3).

The card counts 116 request tasks: 92 llm-style and 24 human-style, with 59 at depth 1, 30 at depth 2 and 27
at depth 3 or more. When the build's own count differs, the run uses its own count and reports the
difference. Selection is a frozen dataclass, so these tests build one by hand and drive counts() and
report() with it.

The hand selection holds seven tasks: five llm-style and two human-style; three at depth 1, two at depth 2,
and two deeper (3 and 5), which counts() folds into 3, standing for 3 or more. Every figure of the card
therefore differs. The report's wording is not specified, so a difference is asserted as the card's figure or
the delta between the two counts appearing in the report as a whole number: any statement of a difference
names one of them. Funnel figures, token counts and query ids are chosen so that none of those numbers
appears by accident.
"""

import re

import pytest

from p2_assembly.tasks import RequestTask, Selection, report

FUNNEL = [
    ("W-GURU queries", 640),
    ("not one of phase 0's tasks", 600),
    ("single operation", 512),
    ("kind op", 401),
    ("no question mark", 310),
    ("required non-path parameter or request body", 145),
    ("request-side $ref", 61),
    ("stub-pretty render within the token limit", 7),
]

SEVEN_TASKS = [
    RequestTask("guru-alpha", "kennel.yaml", "kennel.yaml#/paths/~1breeds/post", "llm", 1, 812),
    RequestTask("guru-bravo", "kennel.yaml", "kennel.yaml#/paths/~1litters/post", "llm", 1, 1934),
    RequestTask("guru-charlie", "kennel.yaml", "kennel.yaml#/paths/~1owners/put", "llm", 2, 2471),
    RequestTask("guru-delta", "registry.yaml", "registry.yaml#/paths/~1manifests/post", "llm", 3, 3305),
    RequestTask("guru-echo", "registry.yaml", "registry.yaml#/paths/~1imports/post", "llm", 5, 4126),
    RequestTask("guru-foxtrot", "registry.yaml", "registry.yaml#/paths/~1exports/post", "human", 1, 5260),
    RequestTask("guru-golf", "kennel.yaml", "kennel.yaml#/paths/~1shows/patch", "human", 2, 5874),
]

# Each figure the hand selection differs on: the card's value and the delta from the selection's own value.
DIFFERENCES = [
    pytest.param(116, 109, id="total"),
    pytest.param(92, 87, id="llm-style"),
    pytest.param(24, 22, id="human-style"),
    pytest.param(59, 56, id="depth-1"),
    pytest.param(30, 28, id="depth-2"),
    pytest.param(27, 25, id="depth-3-or-more"),
]


def whole_number(value):
    """A pattern for value as a number of its own, not part of a longer one."""
    return rf"(?<!\d){value}(?!\d)"


@pytest.fixture
def seven_task_selection():
    """A selection of seven tasks, every figure of which differs from the card's."""
    return Selection(seed=20261109, funnel=list(FUNNEL), tasks=list(SEVEN_TASKS))


def test_counts_by_style_are_the_selection_own_tasks(seven_task_selection):
    by_style, _ = seven_task_selection.counts()
    assert by_style == {"llm": 5, "human": 2}


def test_counts_by_depth_are_the_selection_own_tasks_with_3_standing_for_3_or_more(seven_task_selection):
    _, by_depth = seven_task_selection.counts()
    assert by_depth == {1: 3, 2: 2, 3: 2}


@pytest.mark.parametrize(("card", "delta"), DIFFERENCES)
def test_report_names_each_difference_from_the_card(card, delta, seven_task_selection):
    text = report(seven_task_selection)
    assert re.search(f"{whole_number(card)}|{whole_number(delta)}", text) is not None


def test_report_of_an_empty_selection_names_the_card_count():
    empty = Selection(seed=20261109, funnel=[(label, 0) for label, _ in FUNNEL], tasks=[])
    text = report(empty)
    assert re.search(whole_number(116), text) is not None
