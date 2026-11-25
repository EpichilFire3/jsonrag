"""Every logged reply graded strict and repaired (.spec/p2-assembly-card.md, Behaviour 21 and 22, Failure 34 and 35,
Addendum 8 requirement 73).

Request validity uses phase 0's grader unchanged (requirement 21): a request row's strict score is Phase0.is_valid on
the task's gold operation and the reply, and its repaired score Phase0.is_valid on the reply with its missing closing
brackets appended. A request task's gold operation, as phase 0's grader takes it, is p2_assembly.phase_0.grader_task,
the one derivation from the operation the task renders. A reply phase 0's grader accepts is built by phase 0's own
selftest (build_valid_reply, tests/p2_assembly/conftest.py), as compact JSON, so it is complete: nothing is left to
append. The selftest's synth is not phase 0's grader, so a request it builds can be one the grader rejects; the result
must still equal phase 0's grader on it, and most such requests are hits.

Factual accuracy (requirements 21 and 73) parses the reply with phase 0's parser, one JSON object with one complete
code fence stripped, and reads its `answer` key, a missing key being a miss. Values compare by JSON type: a boolean
equals only a boolean, numbers compare numerically, a string never equals a number, and strings compare exactly. The
strict score is primary; the repaired score appends the missing closing brackets at the very end of the reply and
nothing else (requirement 22), so a reply cut off inside a code fence is a miss on both. The grader's documented
contract: a reply cut inside a string, or whose brackets do not nest, is not repaired. An unparseable reply is a strict
miss (Failure 35), and a fact a render does not show is graded like any other (Failure 34), so every factual task is
graded in every cell it is sent in.

The rows are built as stage 2b writes them, one per cell a task is sent in, answered by DeepSeek through its pinned
provider, and each is graded on its own by Grader.grade. The plan is the hand plan of tests/p2_assembly/conftest.py
(hand_plan): one request task and three factual tasks on the pets document, whose answers are an integer, a string with a
letter whose case can change, and a boolean, so each reply below is written from the task's own answer; phase 0's harness
runs over that hand corpus (hand_phase_0). Which JSON types compare equal is test_answer_equality.py's, and how a cut reply
is closed test_bracket_repair.py's: here a reply is graded through the grader's own parse and lookup, one case per kind of
row. Grading is local: no connection leaves this machine.
"""

import json

import pytest
from gate_stub import DEEPSEEK, REPLY_PROVIDER
from stage_stub import STANDING_USAGE

from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.grading import GradedRow, Grader
from p2_assembly.phase_0 import grader_task
from p2_assembly.stage_2b import MeasuredRow

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

ANCHOR = "inline-stub + minified"
POINTERS = "pointers + minified"

REQUEST_REPLIES = [
    pytest.param(lambda gold: gold, id="gold-request"),
    pytest.param(lambda gold: f"```json\n{gold}\n```", id="gold-request-in-a-code-fence"),
    pytest.param(lambda gold: gold.rstrip("]}"), id="gold-request-cut-before-its-closing-brackets"),
    pytest.param(lambda gold: f"{gold}\n{gold}", id="gold-request-twice"),
    pytest.param(lambda gold: "{}", id="empty-object"),
    pytest.param(lambda gold: '{"answer": true}', id="factual-reply"),
    pytest.param(lambda gold: "not json", id="unparseable"),
]

REQUEST_SCORES = [
    pytest.param(lambda gold: gold, (True, True), id="gold-request"),
    pytest.param(lambda gold: gold.rstrip("]}"), (False, True), id="gold-request-cut-before-its-closing-brackets"),
    pytest.param(lambda gold: "not json", (False, False), id="unparseable"),
]

# One case per kind of answer, through the grader's own lookup: a reply of the task's own answer is a hit, a reply of
# another type is a miss.
ANSWER_REPLIES = [
    pytest.param("minimum", lambda answer: json.dumps({"answer": answer}), True, id="number-same-integer"),
    pytest.param("minimum", lambda answer: json.dumps({"answer": str(answer)}), False, id="number-written-as-a-string"),
    pytest.param("default", lambda answer: json.dumps({"answer": answer}), True, id="string-same-string"),
    pytest.param("default", lambda answer: json.dumps({"answer": answer.swapcase()}), False, id="string-case-differs"),
    pytest.param("required", lambda answer: json.dumps({"answer": answer}), True, id="boolean-same-boolean"),
    pytest.param(
        "required", lambda answer: json.dumps({"answer": int(answer)}), False, id="boolean-written-as-a-number"
    ),
]

PARSED_REPLIES = [
    pytest.param(lambda n: f'{{"answer": {n}}}', True, id="one-object"),
    pytest.param(lambda n: f'```json\n{{"answer": {n}}}\n```', True, id="answer-in-a-code-fence"),
    pytest.param(lambda n: f'{{"answer": {n}, "basis": "the schema"}}', True, id="answer-beside-another-key"),
    pytest.param(lambda n: f'{{"value": {n}}}', False, id="missing-answer-key"),
    pytest.param(lambda n: f'{{"Answer": {n}}}', False, id="answer-key-in-another-case"),
    pytest.param(lambda n: '{"answer": null}', False, id="answer-null"),
    pytest.param(lambda n: "{}", False, id="empty-object"),
    pytest.param(lambda n: "not json", False, id="unparseable"),
    pytest.param(lambda n: "", False, id="empty-reply"),
    pytest.param(lambda n: f"The answer is {n}.", False, id="prose-answer"),
    pytest.param(lambda n: f"{{'answer': {n}}}", False, id="single-quoted-key"),
]

REPAIRED_REPLIES = [
    pytest.param(lambda n: f'{{"answer": {n}}}', (True, True), id="complete-hit"),
    pytest.param(lambda n: f'{{"answer": {n + 1}}}', (False, False), id="complete-miss"),
    pytest.param(lambda n: f'{{"answer": {n}', (False, True), id="cut-before-the-closing-brace"),
    pytest.param(lambda n: f'{{"answer": {n},', (False, False), id="cut-after-a-comma"),
    pytest.param(lambda n: f'{{"answer": {n}, "basis": "the minimum', (False, False), id="cut-inside-a-string"),
    pytest.param(lambda n: f'```json\n{{"answer": {n}', (False, False), id="cut-inside-an-open-fence"),
]

WRONG_OR_MISSING_ANSWERS = [
    pytest.param(lambda answer: "{}", id="missing-answer-key"),
    pytest.param(lambda answer: json.dumps({"answer": [answer]}), id="answer-wrapped-in-a-list"),
    pytest.param(lambda answer: "I cannot find this field in the operation.", id="no-answer-given"),
]


def build_row(task, kind, cell, content):
    """The row stage 2b writes for the task in the cell on DeepSeek, served by its pinned provider, with content as the
    reply."""
    return MeasuredRow(
        task=task,
        kind=kind,
        cell=cell,
        is_repeat=False,
        model=DEEPSEEK,
        served_model=DEEPSEEK,
        provider=REPLY_PROVIDER[DEEPSEEK],
        call=f"call-{task}-{cell}",
        shared_with=(),
        content=content,
        finish_reason="stop",
        usage=STANDING_USAGE,
        from_cache=False,
        sent_at=None,
        duration_seconds=None,
        attempts=1,
    )


@pytest.fixture(scope="module")
def grader(hand_phase_0, hand_plan):
    """The grader of the hand plan, with phase 0's harness over the hand corpus."""
    return Grader(hand_phase_0, hand_plan)


@pytest.fixture(scope="module")
def facts(hand_plan):
    """The hand plan's factual tasks by kind."""
    return {task.kind: task for task in hand_plan.factual_tasks}


@pytest.fixture(scope="module")
def make_fact_row(facts):
    """Make the row of a factual task of the kind given, in the anchor cell, with the reply given."""

    def make_fact_row(kind, content, cell=ANCHOR):
        return build_row(derive_task_id(facts[kind]), "factual", cell, content)

    return make_fact_row


@pytest.fixture(scope="module")
def grade_request(hand_plan, hand_phase_0, grader, build_valid_reply):
    """Grade the plan's request task on the reply build_reply makes from its gold reply: the graded row, the reply and
    its grader_task operation."""
    request_task = hand_plan.request_tasks[0]
    operation = grader_task(request_task)
    gold = build_valid_reply(hand_phase_0, operation)

    def grade_request(build_reply):
        reply = build_reply(gold)
        return grader.grade(build_row(derive_task_id(request_task), "request", ANCHOR, reply)), reply, operation

    return grade_request


def test_grader_grades_each_request_task_against_its_gold_operation(hand_plan, grader):
    expected = {derive_task_id(task): grader_task(task) for task in hand_plan.request_tasks}
    assert {task: grader.requests[task] for task in expected} == expected


@pytest.mark.parametrize("build_reply", REQUEST_REPLIES)
def test_request_reply_strict_score_equals_phase_0s_grader(build_reply, hand_phase_0, grade_request):
    graded, reply, operation = grade_request(build_reply)
    assert graded.strict == hand_phase_0.is_valid(operation, reply)


@pytest.mark.parametrize(("build_reply", "scores"), REQUEST_SCORES)
def test_request_reply_is_scored_strict_and_repaired(build_reply, scores, grade_request):
    graded, _, _ = grade_request(build_reply)
    assert (graded.strict, graded.repaired) == scores


@pytest.mark.parametrize(("kind", "build_reply", "is_hit"), ANSWER_REPLIES)
def test_factual_answer_is_a_hit_only_on_the_tasks_own_answer(kind, build_reply, is_hit, facts, grader, make_fact_row):
    graded = grader.grade(make_fact_row(kind, build_reply(facts[kind].answer)))
    assert graded.strict == is_hit


@pytest.mark.parametrize(("build_reply", "is_hit"), PARSED_REPLIES)
def test_factual_reply_is_parsed_as_one_json_object(build_reply, is_hit, facts, grader, make_fact_row):
    graded = grader.grade(make_fact_row("minimum", build_reply(facts["minimum"].answer)))
    assert graded.strict == is_hit


@pytest.mark.parametrize(("build_reply", "scores"), REPAIRED_REPLIES)
def test_factual_reply_is_scored_strict_and_repaired(build_reply, scores, facts, grader, make_fact_row):
    graded = grader.grade(make_fact_row("minimum", build_reply(facts["minimum"].answer)))
    assert (graded.strict, graded.repaired) == scores


def test_correct_answer_is_a_hit_in_every_cell(facts, grader, make_fact_row):
    rows = [
        make_fact_row(kind, json.dumps({"answer": fact.answer}), cell)
        for kind, fact in facts.items()
        for cell in (ANCHOR, POINTERS)
    ]
    assert sorted((row.call, row.cell, row.strict) for row in map(grader.grade, rows)) == sorted(
        (row.call, row.cell, True) for row in rows
    )


@pytest.mark.parametrize("build_reply", WRONG_OR_MISSING_ANSWERS)
def test_wrong_or_missing_answer_is_a_miss_in_every_cell(build_reply, facts, grader, make_fact_row):
    rows = [
        make_fact_row(kind, build_reply(fact.answer), cell)
        for kind, fact in facts.items()
        for cell in (ANCHOR, POINTERS)
    ]
    assert sorted((row.call, row.cell, row.strict) for row in map(grader.grade, rows)) == sorted(
        (row.call, row.cell, False) for row in rows
    )


def test_graded_row_is_a_measured_row(grader, make_fact_row):
    graded = grader.grade(make_fact_row("minimum", "not json"))
    assert (isinstance(graded, GradedRow), isinstance(graded, MeasuredRow)) == (True, True)


def test_graded_row_keeps_the_measured_row(grader, make_fact_row):
    row = make_fact_row("minimum", "not json")
    graded = grader.grade(row)
    assert {name: getattr(graded, name) for name in MeasuredRow.model_fields} == {
        name: getattr(row, name) for name in MeasuredRow.model_fields
    }


def test_grade_scores_each_row_on_its_own_reply(facts, grader, make_fact_row):
    answer = facts["minimum"].answer
    hit, cut = f'{{"answer": {answer}}}', f'{{"answer": {answer}'
    graded = [grader.grade(make_fact_row("minimum", reply)) for reply in (hit, "not json", cut)]
    assert [(row.content, row.strict, row.repaired) for row in graded] == [
        (hit, True, True),
        ("not json", False, False),
        (cut, False, True),
    ]
