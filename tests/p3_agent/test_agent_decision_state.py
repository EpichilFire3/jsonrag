"""A run that is not complete chooses nothing (.epf3/spec/p3-agent-card.md, Failure 48; ticket criterion 8), and a
complete run without converge rows has only the screen's findings (decide's documented contract in the surface bundle:
"A run that is not complete chooses nothing ... A complete run without converge rows has only the screen's findings").

The rows are a whole run's (tests/p3_agent/agent_rows.py): a screen that leads with hybrid and carries explicit, and
converge rows in which the cheaper unresolved runner-up would be chosen. A paused run is the requirement's case; a
stopped one is the docstring's "not complete".
"""

import pytest
from agent_rows import CHEAPER_2_PERCENT, COMPLETE, SCREEN_MISSES, build_run_rows, build_screen_rows, unfinished_status

from p3_agent.decision import DEEPSEEK, GEMMA, decide

RUNNER_UP_CHOSEN = {(DEEPSEEK, "runner-up", "w-guru"): (2, 0), (GEMMA, "runner-up", "w-guru"): (2, 0)}

UNFINISHED = [
    pytest.param("paused", id="paused"),
    pytest.param("stopped", id="stopped"),
]


def build_rows():
    """A whole run's rows in which the cheaper unresolved runner-up would be chosen."""
    return build_run_rows(RUNNER_UP_CHOSEN, tokens={"runner-up": CHEAPER_2_PERCENT})


@pytest.mark.parametrize("state", UNFINISHED)
def test_unfinished_run_chooses_no_converge_configuration(state):
    decision = decide(build_rows(), unfinished_status(state))
    assert decision.converge is None


@pytest.mark.parametrize("state", UNFINISHED)
def test_unfinished_run_chooses_no_screen_lead(state):
    decision = decide(build_rows(), unfinished_status(state))
    assert decision.screen is None


@pytest.mark.parametrize("state", UNFINISHED)
def test_unfinished_run_is_marked_with_its_state(state):
    decision = decide(build_rows(), unfinished_status(state))
    assert decision.state == state


def test_complete_run_without_converge_rows_has_no_converge_decision():
    decision = decide(build_screen_rows(SCREEN_MISSES), COMPLETE)
    assert decision.converge is None
