"""The comparison of two agent runs on the same sample: when a run stops at its limit before the end of the sample, the
two are compared on the questions both answered, and the comparison states how many those are.

Both runs ask the same nine questions in the same order, so a run that stops early answered a first part of them. The
reports are built as the run writes them. How a score is written is not fixed by the spec, so no test reads a score's
digits: a test either finds the count of questions both answered as a whole number in the text, or compares two texts
whose runs differ only in verdicts.
"""

import re

import pytest

from jsonrag_eval.agent_run import AgentReport, AnswerRow
from jsonrag_eval.fhir_agent import compare_runs

SEED = 20261204
LIMIT = 2.0
ORDER = tuple(f"q{number}" for number in range(1, 10))


def build_report(answered, right=frozenset(), is_stopped=False):
    """A run of the nine questions that answered the first `answered` of them, those in `right` right, at 0.01 each."""
    rows = tuple(
        AnswerRow(
            question=identifier,
            template="T01",
            answer="stub",
            is_right=identifier in right,
            cost=0.01,
            tool_calls=1,
        )
        for identifier in ORDER[:answered]
    )
    return AgentReport(
        seed=SEED,
        limit=LIMIT,
        spent=0.01 * answered,
        order=ORDER,
        rows=rows,
        is_stopped=is_stopped,
    )


def states_whole_number(text, number):
    """Whether the number stands in the text as a whole number: not a digit of a longer number or of a decimal."""
    return re.search(rf"(?<![\d.]){number}(?!\d|\.\d)", text) is not None


@pytest.mark.parametrize(
    ("baseline", "after"),
    [
        pytest.param(build_report(9), build_report(6, is_stopped=True), id="after-run-stopped-early"),
        pytest.param(build_report(6, is_stopped=True), build_report(9), id="baseline-stopped-early"),
    ],
)
def test_comparison_states_the_number_of_questions_both_runs_answered(baseline, after):
    assert states_whole_number(compare_runs(baseline, after), 6) is True


def test_comparison_of_two_finished_runs_states_every_question():
    assert states_whole_number(compare_runs(build_report(9), build_report(9)), 9) is True


def test_comparison_ignores_verdicts_on_questions_only_one_run_answered():
    # The after run stopped after q6. The two baselines differ only on q7 to q9, which the after run never answered.
    after = build_report(6, right={"q1", "q2"}, is_stopped=True)
    right_past_the_stop = build_report(9, right={"q1", "q7", "q8", "q9"})
    wrong_past_the_stop = build_report(9, right={"q1"})
    assert compare_runs(right_past_the_stop, after) == compare_runs(wrong_past_the_stop, after)


def test_comparison_changes_with_a_verdict_on_a_question_both_answered():
    # The two baselines differ only on q3, which both runs answered: 1 of 6 right against 2 of 6.
    after = build_report(6, right={"q1", "q2"}, is_stopped=True)
    one_right = build_report(9, right={"q1"})
    two_right = build_report(9, right={"q1", "q3"})
    assert compare_runs(one_right, after) != compare_runs(two_right, after)
