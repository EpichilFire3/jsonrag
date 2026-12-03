"""The scripted run: each question translated into a call, answered and compared with its gold, and the report of the
share expressed, the share answered right and one reason for each template not expressed (generalization spec,
Behaviour 31 and Addendum 1 requirement 49; ticket criterion 4).

The share answered right is over all the questions, expressed or not: Behaviour 31 reports "the share of questions
expressed and answered right", and FHIR passes on it at 50%. A template's reason is the first one a question of it gave;
a template whose questions were all expressed has none (ledger ruling). The translator, the answers and the comparison
are the caller's, built here: six questions over three templates.

    q-01  T01  expressed, answer 3,      gold 3       right
    q-02  T01  expressed, answer 4,      gold 5       wrong
    q-03  T02  not expressed: "needs a link: subject"
    q-04  T02  not expressed: "needs a link: encounter"
    q-05  T03  expressed, answer "zinc", gold "zinc"  right
    q-06  T03  not expressed: "not scripted: rank"
"""

import pytest

from jsonrag_eval.scripted_questions import Call, Case, NotExpressed, run_scripted

CASES = (
    Case(id="q-01", template="T01", gold=3),
    Case(id="q-02", template="T01", gold=5),
    Case(id="q-03", template="T02", gold=1),
    Case(id="q-04", template="T02", gold=2),
    Case(id="q-05", template="T03", gold="zinc"),
    Case(id="q-06", template="T03", gold=7),
)
NOT_EXPRESSED = {
    "q-03": "needs a link: subject",
    "q-04": "needs a link: encounter",
    "q-06": "not scripted: rank",
}
ANSWERS = {"q-01": 3, "q-02": 4, "q-05": "zinc"}


def translate(case):
    """The benchmark's translator: NotExpressed with its reason, else an aggregate call naming the case."""
    if case.id in NOT_EXPRESSED:
        raise NotExpressed(NOT_EXPRESSED[case.id])
    return Call(name="aggregate", arguments={"case": case.id})


def answer(call):
    return ANSWERS[call.arguments["case"]]


def is_equal(product, gold):
    return product == gold


@pytest.fixture
def report():
    return run_scripted(CASES, translate, answer, is_equal)


def outcome_of(report, case):
    (outcome,) = [outcome for outcome in report.outcomes if outcome.case == case]
    return outcome


def test_report_counts_the_questions_the_expressed_and_the_right(report):
    assert (report.total, report.expressed, report.right) == (6, 3, 2)


def test_share_expressed_is_the_expressed_questions_over_all(report):
    assert report.share_expressed == pytest.approx(0.5)


def test_share_right_is_the_right_answers_over_all_questions(report):
    assert report.share_right == pytest.approx(2 / 6)


def test_each_template_not_expressed_keeps_the_first_reason_a_question_gave(report):
    assert dict(report.reasons) == {"T02": "needs a link: subject", "T03": "not scripted: rank"}


def test_not_expressed_question_carries_its_reason_and_is_not_right(report):
    outcome = outcome_of(report, "q-03")
    assert (outcome.template, outcome.reason, outcome.is_right) == ("T02", "needs a link: subject", False)


@pytest.mark.parametrize(
    ("case", "is_right"),
    [
        pytest.param("q-05", True, id="answer-equal-to-the-gold"),
        pytest.param("q-02", False, id="answer-other-than-the-gold"),
    ],
)
def test_expressed_question_is_right_when_the_answer_matches_the_gold(report, case, is_right):
    outcome = outcome_of(report, case)
    assert (outcome.reason, outcome.is_right) == (None, is_right)
