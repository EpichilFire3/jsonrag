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

The rows are built as stage 2b writes them, one per cell of each call stage_2b.list_calls lists for the committed plan
(gate_inputs, tests/p2_assembly/conftest.py), answered by DeepSeek through its pinned provider, and each is graded on
its own by Grader.grade. A factual row is one of the plan's first factual task whose answer is an integer that is not a
boolean, a string with a letter whose case can change, or a boolean, so each reply below is written from that task's
own answer. Grading is local: no connection leaves this machine.
"""

import json
import re

import pytest
from gate_stub import DEEPSEEK, REPLY_PROVIDER
from stage_stub import STANDING_USAGE

from p2_assembly.dry_run import REPEAT_TAG
from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.grading import GradedRow, Grader
from p2_assembly.phase_0 import grader_task
from p2_assembly.stage_2b import MeasuredRow, list_calls

# slow: the committed plan's calls are built over the built corpus
pytestmark = [pytest.mark.slow, pytest.mark.usefixtures("refuse_off_loopback")]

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

NUMBER_REPLIES = [
    pytest.param(lambda n: f'{{"answer": {n}}}', True, id="same-integer"),
    pytest.param(lambda n: f'{{"answer": {n}.0}}', True, id="integer-written-as-a-decimal"),
    pytest.param(lambda n: f'{{"answer": {n}e0}}', True, id="integer-written-with-an-exponent"),
    pytest.param(lambda n: f'{{"answer": "{n}"}}', False, id="number-written-as-a-string"),
    pytest.param(lambda n: f'{{"answer": {n + 1}}}', False, id="other-number"),
]

STRING_REPLIES = [
    pytest.param(lambda s: json.dumps({"answer": s}), True, id="same-string"),
    pytest.param(lambda s: json.dumps({"answer": s.swapcase()}), False, id="case-differs"),
    pytest.param(lambda s: json.dumps({"answer": f" {s}"}), False, id="leading-space"),
    pytest.param(lambda s: json.dumps({"answer": f"{s} "}), False, id="trailing-space"),
    pytest.param(lambda s: json.dumps({"answer": [s]}), False, id="string-wrapped-in-a-list"),
]

BOOLEAN_REPLIES = [
    pytest.param(lambda b: json.dumps({"answer": b}), True, id="same-boolean"),
    pytest.param(lambda b: json.dumps({"answer": not b}), False, id="other-boolean"),
    pytest.param(lambda b: json.dumps({"answer": int(b)}), False, id="boolean-written-as-a-number"),
    pytest.param(lambda b: json.dumps({"answer": json.dumps(b)}), False, id="boolean-written-as-a-string"),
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
    pytest.param(
        lambda n: f'{{"answer": {n}, "basis": {{"fields": ["minimum"', (False, True), id="cut-inside-nested-brackets"
    ),
    pytest.param(lambda n: f'{{"answer": {n}\n', (False, True), id="cut-after-a-trailing-newline"),
    pytest.param(lambda n: f'{{"answer": {n + 1}', (False, False), id="cut-with-a-wrong-answer"),
    pytest.param(lambda n: f'{{"answer": {n},', (False, False), id="cut-after-a-comma"),
    pytest.param(lambda n: '{"answer":', (False, False), id="cut-after-a-colon"),
    pytest.param(lambda n: f'{{"answer": {n}, "basis": "the minimum', (False, False), id="cut-inside-a-string"),
    pytest.param(lambda n: f'{{"answer": {n}]', (False, False), id="brackets-that-do-not-nest"),
    pytest.param(lambda n: f'```json\n{{"answer": {n}', (False, False), id="cut-inside-an-open-fence"),
    pytest.param(lambda n: f'```json\n{{"answer": {n}}}\n', (False, False), id="whole-object-in-an-open-fence"),
    pytest.param(lambda n: f'```json\n{{"answer": {n}\n```', (False, False), id="cut-inside-a-closed-fence"),
    pytest.param(lambda n: "not json", (False, False), id="unparseable"),
]

WRONG_OR_MISSING_ANSWERS = [
    pytest.param(lambda answer: "{}", id="missing-answer-key"),
    pytest.param(lambda answer: json.dumps({"answer": [answer]}), id="answer-wrapped-in-a-list"),
    pytest.param(lambda answer: "I cannot find this field in the operation.", id="no-answer-given"),
]


def build_row(call, cell, content):
    """The row stage 2b writes for call in cell on DeepSeek, served by its pinned provider, with content as the
    reply."""
    return MeasuredRow(
        task=call.task,
        kind=call.kind,
        cell=cell,
        is_repeat=call.tag == REPEAT_TAG,
        model=DEEPSEEK,
        served_model=DEEPSEEK,
        provider=REPLY_PROVIDER[DEEPSEEK],
        call=call.id,
        shared_with=tuple(other for other in call.cells if other != cell),
        content=content,
        finish_reason="stop",
        usage=STANDING_USAGE,
        from_cache=False,
        sent_at=None,
        duration_seconds=None,
        attempts=1,
    )


@pytest.fixture(scope="module")
def grader(phase_0, gate_inputs):
    """The grader of the committed plan, with phase 0's harness over the built corpus."""
    return Grader(phase_0, gate_inputs.plan)


@pytest.fixture(scope="module")
def plan_calls(gate_inputs):
    """The calls of the committed plan's six-cell stage, in task order."""
    return list_calls(gate_inputs.plan, gate_inputs.inventory)


@pytest.fixture(scope="module")
def make_task_row(plan_calls):
    """Make the row of a task's first call in that call's first cell, with the reply given."""
    first = {}
    for call in plan_calls:
        first.setdefault(call.task, call)

    def make_task_row(task, content):
        call = first[task]
        return build_row(call, call.cells[0], content)

    return make_task_row


@pytest.fixture(scope="module")
def make_fact_rows(gate_inputs, plan_calls):
    """Make a row for every factual task in every cell it is sent in, the anchor's repeat included, each with the reply
    build_reply makes from the task's answer."""
    facts = {derive_task_id(task): task for task in gate_inputs.plan.factual_tasks}

    def make_fact_rows(build_reply):
        return [
            build_row(call, cell, build_reply(facts[call.task].answer))
            for call in plan_calls
            if call.task in facts
            for cell in call.cells
        ]

    return make_fact_rows


@pytest.fixture(scope="module")
def grade_request(gate_inputs, phase_0, grader, make_task_row, build_valid_reply):
    """Grade the plan's first request task on the reply build_reply makes from its gold reply: the graded row, the
    reply and its grader_task operation."""
    request_task = gate_inputs.plan.request_tasks[0]
    task = derive_task_id(request_task)
    operation = grader_task(request_task)
    gold = build_valid_reply(phase_0, operation)

    def grade_request(build_reply):
        reply = build_reply(gold)
        return grader.grade(make_task_row(task, reply)), reply, operation

    return grade_request


@pytest.fixture(scope="module")
def gold_requests(gate_inputs, phase_0, build_valid_reply):
    """Every request task of the plan, by task id, with its grader_task operation and the gold reply phase 0's selftest
    builds for that operation, and the ids of the tasks the selftest cannot build one for. The selftest draws strings
    with exrex, which Python's re cannot compile for some patterns (\\p{L}); the #65 preflight records those tasks as
    grader fallbacks, so they are set aside here rather than graded."""
    built = {}
    set_aside = []
    for request_task in gate_inputs.plan.request_tasks:
        task = derive_task_id(request_task)
        operation = grader_task(request_task)
        try:
            built[task] = (operation, build_valid_reply(phase_0, operation))
        except re.error:
            set_aside.append(task)
    return built, set_aside


@pytest.fixture(scope="module")
def pick_fact(gate_inputs):
    """Pick the plan's first factual task whose answer is of the type named: "number", an integer that is not a
    boolean; "string", a string with a letter whose case can change; "boolean"."""
    is_of_type = {
        "number": lambda answer: type(answer) is int,
        "string": lambda answer: type(answer) is str and answer != answer.swapcase(),
        "boolean": lambda answer: type(answer) is bool,
    }

    def pick_fact(answer_type):
        return next(task for task in gate_inputs.plan.factual_tasks if is_of_type[answer_type](task.answer))

    return pick_fact


@pytest.fixture(scope="module")
def grade_fact(grader, make_task_row, pick_fact):
    """Grade the factual task pick_fact picks for the answer type named on the reply build_reply makes from its
    answer."""

    def grade_fact(answer_type, build_reply):
        fact = pick_fact(answer_type)
        return grader.grade(make_task_row(derive_task_id(fact), build_reply(fact.answer)))

    return grade_fact


def test_grader_grades_each_request_task_against_its_gold_operation(gate_inputs, grader):
    expected = {derive_task_id(task): grader_task(task) for task in gate_inputs.plan.request_tasks}
    assert {task: grader.requests[task] for task in expected} == expected


@pytest.mark.parametrize("build_reply", REQUEST_REPLIES)
def test_request_reply_strict_score_equals_phase_0s_grader(build_reply, phase_0, grade_request):
    graded, reply, operation = grade_request(build_reply)
    assert graded.strict == phase_0.is_valid(operation, reply)


def test_both_scores_of_every_request_tasks_gold_reply_equal_phase_0s_grader_on_its_operation(
    gate_inputs, phase_0, grader, make_task_row, gold_requests
):
    """The gold reply is compact JSON, complete, so appending its missing closing brackets leaves it as it is and the
    repaired score is phase 0's grader on the same reply. The tasks set aside must stay a small minority."""
    built, set_aside = gold_requests
    graded = [grader.grade(make_task_row(task, reply)) for task, (_, reply) in built.items()]
    assert sorted((row.task, row.strict, row.repaired) for row in graded) == sorted(
        (task, phase_0.is_valid(operation, reply), phase_0.is_valid(operation, reply))
        for task, (operation, reply) in built.items()
    )
    total = len(gate_inputs.plan.request_tasks)
    assert 10 * len(set_aside) <= total, (
        f"{len(set_aside)} of {total} request tasks have no gold request phase 0's selftest can build "
        f"(more than 10%): {set_aside}"
    )


def test_gold_reply_is_a_strict_hit_for_at_least_90_percent_of_the_request_tasks(grader, make_task_row, gold_requests):
    """Phase 0's selftest ignores a pattern behind allOf or $ref, so for some operations it builds a body phase 0's
    grader rightly rejects; those misses must stay at most 10% of the request tasks graded."""
    built, _ = gold_requests
    graded = [grader.grade(make_task_row(task, reply)) for task, (_, reply) in built.items()]
    misses = sorted(row.task for row in graded if not row.strict)
    assert 10 * len(misses) <= len(graded), (
        f"{len(misses)} of {len(graded)} request tasks graded miss on their gold reply (more than 10%): {misses}"
    )


@pytest.mark.parametrize(("build_reply", "scores"), REQUEST_SCORES)
def test_request_reply_is_scored_strict_and_repaired(build_reply, scores, grade_request):
    graded, _, _ = grade_request(build_reply)
    assert (graded.strict, graded.repaired) == scores


@pytest.mark.parametrize(("build_reply", "is_hit"), NUMBER_REPLIES)
def test_number_answer_compares_numerically(build_reply, is_hit, grade_fact):
    graded = grade_fact("number", build_reply)
    assert graded.strict == is_hit


@pytest.mark.parametrize(("build_reply", "is_hit"), STRING_REPLIES)
def test_string_answer_compares_exactly(build_reply, is_hit, grade_fact):
    graded = grade_fact("string", build_reply)
    assert graded.strict == is_hit


@pytest.mark.parametrize(("build_reply", "is_hit"), BOOLEAN_REPLIES)
def test_boolean_answer_equals_only_a_boolean(build_reply, is_hit, grade_fact):
    graded = grade_fact("boolean", build_reply)
    assert graded.strict == is_hit


@pytest.mark.parametrize(("build_reply", "is_hit"), PARSED_REPLIES)
def test_factual_reply_is_parsed_as_one_json_object(build_reply, is_hit, grade_fact):
    graded = grade_fact("number", build_reply)
    assert graded.strict == is_hit


@pytest.mark.parametrize(("build_reply", "scores"), REPAIRED_REPLIES)
def test_factual_reply_is_scored_strict_and_repaired(build_reply, scores, grade_fact):
    graded = grade_fact("number", build_reply)
    assert (graded.strict, graded.repaired) == scores


def test_correct_answer_is_a_hit_in_every_cell(grader, make_fact_rows):
    rows = make_fact_rows(lambda answer: json.dumps({"answer": answer}))
    graded = [grader.grade(row) for row in rows]
    assert sorted((row.call, row.cell, row.strict) for row in graded) == sorted(
        (row.call, row.cell, True) for row in rows
    )


@pytest.mark.parametrize("build_reply", WRONG_OR_MISSING_ANSWERS)
def test_wrong_or_missing_answer_is_a_miss_in_every_cell(build_reply, grader, make_fact_rows):
    rows = make_fact_rows(build_reply)
    graded = [grader.grade(row) for row in rows]
    assert sorted((row.call, row.cell, row.strict) for row in graded) == sorted(
        (row.call, row.cell, False) for row in rows
    )


def test_graded_row_is_a_measured_row(gate_inputs, grader, make_task_row):
    row = make_task_row(derive_task_id(gate_inputs.plan.factual_tasks[0]), "not json")
    graded = grader.grade(row)
    assert (isinstance(graded, GradedRow), isinstance(graded, MeasuredRow)) == (True, True)


def test_graded_row_keeps_the_measured_row(gate_inputs, grader, make_task_row):
    row = make_task_row(derive_task_id(gate_inputs.plan.factual_tasks[0]), "not json")
    graded = grader.grade(row)
    assert {name: getattr(graded, name) for name in MeasuredRow.model_fields} == {
        name: getattr(row, name) for name in MeasuredRow.model_fields
    }


def test_grade_scores_each_row_on_its_own_reply(grader, make_task_row, pick_fact):
    fact = pick_fact("number")
    hit = f'{{"answer": {fact.answer}}}'
    cut = f'{{"answer": {fact.answer}'
    rows = [make_task_row(derive_task_id(fact), reply) for reply in (hit, "not json", cut)]
    graded = [grader.grade(row) for row in rows]
    assert [(row.content, row.strict, row.repaired) for row in graded] == [
        (hit, True, True),
        ("not json", False, False),
        (cut, False, True),
    ]
