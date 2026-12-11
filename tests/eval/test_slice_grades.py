"""The slice's two grades (jsonrag_eval.slice_reply): the script grade reads the answer field as the repair parser reads
it, and the judge reads the question, the correct answer and the whole reply.

Spec items (final-comparison): Behaviour 25 (every reply carries a structured answer field and one sentence), 26 (a script
grade and a judge grade, never merged; the judge reads the whole reply against the gold); Failure 34 (a reply the repair
parser cannot read gets script grade "wrong", and the judge still grades it); Addendum 1 clarification 9 (no reply on the
last turn is an unreadable reply) and 10 (a judge reply with no verdict gives judge grade "unreadable").

A readable reply is written as a JSON object whose answer field is ANSWER_KEY (ledger ruling R1). The gold is the
certificate document's operation id, "rotateCertificate".
"""

import json

import pytest
from slice_fixtures import JUDGE_REPLY, UNREADABLE
from sweep_fixtures import FIELD_GOLD

from jsonrag_eval.slice_reply import ANSWER_KEY, VERDICT_KEY, judge_messages, read_answer, read_verdict, script_grade

QUESTION = "Which operation rotates a certificate?"


def test_unreadable_reply_is_graded_wrong():
    assert script_grade(FIELD_GOLD, UNREADABLE) == "wrong"


def test_missing_reply_is_graded_wrong():
    assert script_grade(FIELD_GOLD, None) == "wrong"


def test_prose_reply_holds_no_answer_field():
    assert read_answer(UNREADABLE)[0] is False


@pytest.mark.parametrize(
    ("given", "grade"),
    [
        pytest.param("rotateCertificate", "right", id="the-gold"),
        pytest.param("listCertificates", "wrong", id="another-operation"),
    ],
)
def test_answer_field_is_graded_against_the_gold(given, grade):
    reply = json.dumps({ANSWER_KEY: given})
    assert script_grade(FIELD_GOLD, reply) == grade


def fenced(value):
    """One JSON object inside a json code fence, the form the repair parser accepts."""
    return "```json\n" + json.dumps(value) + "\n```"


def test_fenced_reply_holds_the_answer_field():
    assert read_answer(fenced({ANSWER_KEY: "rotateCertificate"})) == (True, "rotateCertificate")


def test_fenced_reply_that_matches_the_gold_is_graded_right():
    assert script_grade(FIELD_GOLD, fenced({ANSWER_KEY: "rotateCertificate"})) == "right"


def test_judge_reply_without_a_verdict_is_unreadable():
    assert read_verdict(JUDGE_REPLY) == "unreadable"


@pytest.mark.parametrize("verdict", ["right", "wrong"])
def test_fenced_judge_verdict_is_read_as_that_verdict(verdict):
    assert read_verdict(fenced({VERDICT_KEY: verdict})) == verdict


def judge_text(reply):
    return "\n".join(message.content for message in judge_messages(QUESTION, FIELD_GOLD, reply))


def test_judge_reads_the_whole_reply():
    assert UNREADABLE in judge_text(UNREADABLE)


def test_judge_reads_the_correct_answer():
    assert "rotateCertificate" in judge_text(UNREADABLE)
