"""Grading an agent's plan against an agent task (.epf3/spec/p3-agent-card.md, Behaviour 11, 19, 20, 21 and 22, Failure 52
and 53).

The model answers with a plan, {"requests": [{"method", "path", "params", "body"}, ...]} (requirement 11). A plan request
is valid when phase 0's grader accepts it against the gold operation it targets; a task succeeds when every gold
operation, equivalents allowed, is covered by one valid request; extra requests are allowed and counted; operation
selection, the right operations ignoring validity, is reported beside success (requirement 19). The primary grade,
success at limit 8, needs the agent to have finished within 8 tool calls; the secondary grade, limit 15, drops that
condition (requirements 20 and 21), and success at every limit from 1 to 15 comes from the same row (requirement 22). An
agent with no final plan, and a reply that does not parse as the plan shape, fail both grades (Failure 52 and 53).

The task is one hand-written W-GURU query on one hand-written document of four GET operations: /pets, its gold
equivalent /animals, /owners with a required integer query parameter `limit`, and /toys, which no gold operation names.
The query's gold operations are GET /pets (equivalent GET /animals) and GET /owners. Phase 0's own harness is loaded
over that corpus. A valid request is the one phase 0's selftest builds for the operation (Phase0.build_gold_request,
Python's global random seeded first and restored after), its parameter groups moved into the plan's `params` and its
body into `body`; the invalid one is the /owners request with its required query parameter left out. Grading is local:
no connection leaves this machine.
"""

import json
import random

import pytest

from jsonrag_eval.queries import GoldOp, Query
from p2_assembly.phase_0 import Phase0Task, load_phase_0
from p3_agent.plan_grading import AgentOutcome, PlanGrader, load_harnesses

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

DOC = "guru-plans.json"
TASK = "guru-0001"
TASK_TEXT = "list the pets and the first owners"
CELL = "tools-only"
MODEL = "openai/gpt-oss-20b"
SEED = 20261127
PARAMETER_GROUPS = ("path_params", "query", "headers", "cookies")
WITHIN_8 = 5


def list_operation(operation_id, summary, parameters=()):
    """A GET operation answering 200 with an array of strings, with the parameters given."""
    operation = {
        "operationId": operation_id,
        "summary": summary,
        "responses": {
            "200": {
                "description": summary,
                "content": {"application/json": {"schema": {"type": "array", "items": {"type": "string"}}}},
            }
        },
    }
    return {**operation, "parameters": list(parameters)} if parameters else operation


DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand plans", "version": "1.0.0"},
    "paths": {
        "/pets": {"get": list_operation("listPets", "List pets")},
        "/animals": {"get": list_operation("listAnimals", "List animals")},
        "/owners": {
            "get": list_operation(
                "listOwners",
                "List owners",
                [
                    {
                        "name": "limit",
                        "in": "query",
                        "required": True,
                        "schema": {"type": "integer", "minimum": 1, "maximum": 50},
                    }
                ],
            )
        },
        "/toys": {"get": list_operation("listToys", "List toys")},
    },
}

QUERY = Query(
    id=TASK,
    workload="w-guru",
    doc=DOC,
    style="llm",
    text=TASK_TEXT,
    gold=(
        GoldOp(method="GET", path="/pets", files=(DOC,), equivalents=(("GET", "/animals"),)),
        GoldOp(method="GET", path="/owners", files=(DOC,), equivalents=()),
    ),
    gold_pointer=None,
    author="annotator-1",
    scope=(DOC,),
    quartile=1,
)

LIMITS = [
    pytest.param(0, (True, True), id="0-tool-calls"),
    pytest.param(8, (True, True), id="8-tool-calls-at-the-primary-limit"),
    pytest.param(9, (False, True), id="9-tool-calls-one-over"),
    pytest.param(15, (False, True), id="15-tool-calls-at-the-secondary-limit"),
]

SELECTIONS = [
    pytest.param(("pets", "owners"), (2, 2), id="both"),
    pytest.param(("pets",), (1, 2), id="one-of-two"),
    pytest.param(("pets", "owners-without-limit"), (2, 2), id="invalid-request-still-selected"),
    pytest.param(("pets", "animals"), (1, 2), id="two-requests-for-one-gold-operation"),
    pytest.param((), (0, 2), id="empty-plan"),
]

COVERING_PLANS = [
    pytest.param(("pets", "owners"), id="in-gold-order"),
    pytest.param(("owners", "pets"), id="in-reverse-order"),
    pytest.param(("pets", "owners", "toys"), id="with-an-extra-request-to-another-operation"),
    pytest.param(("pets", "owners", "pets"), id="with-a-second-request-for-a-gold-operation"),
]

NOT_PLAN_SHAPE = [
    pytest.param(lambda requests: "not json", id="not-json"),
    pytest.param(lambda requests: "", id="empty-reply"),
    pytest.param(lambda requests: "{}", id="empty-object"),
    pytest.param(lambda requests: json.dumps({"requests": "GET /pets"}), id="requests-not-a-list"),
    pytest.param(
        lambda requests: json.dumps({"requests": [{"method": "GET", "params": {}, "body": None}, requests["owners"]]}),
        id="request-without-a-path",
    ),
]


@pytest.fixture(scope="module")
def plans_phase_0(tmp_path_factory):
    """Phase 0's own harness over a corpus whose W-GURU holds only the hand document."""
    root = tmp_path_factory.mktemp("plans-corpus")
    (root / "w-guru").mkdir()
    (root / "w-guru" / DOC).write_text(json.dumps(DOCUMENT) + "\n", encoding="utf-8")
    return load_phase_0(root)


def build_plan_request(phase_0, method, path):
    """The request phase 0's selftest builds for the operation, in the plan's shape. The selftest draws from Python's
    global random, so it is seeded first and its state restored after."""
    state = random.getstate()
    random.seed(SEED)
    try:
        request = phase_0.build_gold_request(Phase0Task(TASK, DOC, (method, path), TASK_TEXT))
    finally:
        random.setstate(state)
    return {
        "method": request["method"],
        "path": request["path"],
        "params": {group: request[group] for group in PARAMETER_GROUPS if group in request},
        "body": request.get("body"),
    }


@pytest.fixture(scope="module")
def requests(plans_phase_0):
    """Plan requests by name: a valid one for each operation of the document, and the /owners request without its
    required query parameter."""
    built = {
        name: build_plan_request(plans_phase_0, "GET", path)
        for name, path in (("pets", "/pets"), ("animals", "/animals"), ("owners", "/owners"), ("toys", "/toys"))
    }
    owners = built["owners"]
    return {**built, "owners-without-limit": {**owners, "params": {**owners["params"], "query": {}}}}


@pytest.fixture(scope="module")
def grader(plans_phase_0):
    """The plan grader of the one hand task, over phase 0's harness on the hand corpus."""
    return PlanGrader(plans_phase_0, {TASK: QUERY})


@pytest.fixture(scope="module")
def grade_reply(grader):
    """Grade the reply given as the final reply of an agent that made the tool calls given."""

    def grade_reply(reply, tool_calls=WITHIN_8):
        return grader.grade(AgentOutcome(CELL, MODEL, TASK, tool_calls, reply))

    return grade_reply


@pytest.fixture(scope="module")
def grade_plan(requests, grade_reply):
    """Grade the plan of the named requests, in the order given."""

    def grade_plan(names, tool_calls=WITHIN_8):
        return grade_reply(json.dumps({"requests": [requests[name] for name in names]}), tool_calls)

    return grade_plan


def test_plan_with_one_valid_request_per_gold_operation_succeeds_at_both_limits_within_8_tool_calls(grade_plan):
    grade = grade_plan(("pets", "owners"), tool_calls=WITHIN_8)
    assert (grade.succeeds_at(8), grade.succeeds_at(15)) == (True, True)


def test_plan_finished_after_11_tool_calls_fails_the_primary_grade_and_succeeds_at_limit_15(grade_plan):
    grade = grade_plan(("pets", "owners"), tool_calls=11)
    assert (grade.succeeds_at(8), grade.succeeds_at(15)) == (False, True)


@pytest.mark.parametrize(("tool_calls", "grades"), LIMITS)
def test_finished_plan_succeeds_at_the_limits_its_tool_calls_reach(tool_calls, grades, grade_plan):
    grade = grade_plan(("pets", "owners"), tool_calls=tool_calls)
    assert (grade.succeeds_at(8), grade.succeeds_at(15)) == grades


def test_plan_finished_after_11_tool_calls_succeeds_from_limit_11_to_15(grade_plan):
    grade = grade_plan(("pets", "owners"), tool_calls=11)
    assert [grade.succeeds_at(limit) for limit in range(1, 16)] == [False] * 10 + [True] * 5


def test_plan_covering_one_of_two_gold_operations_fails(grade_plan):
    grade = grade_plan(("pets",))
    assert (grade.is_success, grade.succeeds_at(8), grade.succeeds_at(15)) == (False, False, False)


@pytest.mark.parametrize(("names", "selection"), SELECTIONS)
def test_operation_selection_reports_the_gold_operations_the_plan_targets(names, selection, grade_plan):
    grade = grade_plan(names)
    assert (grade.selected, grade.gold) == selection


def test_plan_with_an_invalid_request_for_a_gold_operation_fails(grade_plan):
    grade = grade_plan(("pets", "owners-without-limit"))
    assert (grade.is_success, grade.succeeds_at(15)) == (False, False)


def test_request_targeting_a_gold_equivalent_covers_that_gold_operation(grade_plan):
    grade = grade_plan(("animals", "owners"))
    assert (grade.is_success, grade.succeeds_at(8)) == (True, True)


@pytest.mark.parametrize("names", COVERING_PLANS)
def test_plan_covering_every_gold_operation_succeeds(names, grade_plan):
    grade = grade_plan(names)
    assert grade.is_success is True


def test_extra_request_is_counted(grade_plan):
    grade = grade_plan(("pets", "owners", "toys"))
    assert grade.extras == 1


@pytest.mark.parametrize("build_reply", NOT_PLAN_SHAPE)
def test_reply_that_does_not_parse_as_the_plan_shape_fails_both_grades(build_reply, requests, grade_reply):
    grade = grade_reply(build_reply(requests))
    assert (grade.is_success, grade.succeeds_at(8), grade.succeeds_at(15)) == (False, False, False)


def test_agent_with_no_final_plan_after_15_tool_calls_fails_both_grades(grade_reply):
    grade = grade_reply(None, tool_calls=15)
    assert (grade.is_success, grade.succeeds_at(8), grade.succeeds_at(15)) == (False, False, False)


def test_agent_with_no_final_plan_is_not_finished(grade_reply):
    grade = grade_reply(None, tool_calls=15)
    assert grade.is_finished is False


def test_grade_keeps_the_outcomes_cell_model_task_and_tool_calls(grade_plan):
    grade = grade_plan(("pets", "owners"), tool_calls=11)
    assert (grade.cell, grade.model, grade.task, grade.tool_calls) == (CELL, MODEL, TASK, 11)


BIG_DOC = "big-plans.json"
BIG_TASK = "big-0001"
BIG_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand big plans", "version": "1.0.0"},
    "paths": {
        "/widgets": {
            "get": list_operation(
                "listWidgets",
                "List widgets",
                [
                    {
                        "name": "limit",
                        "in": "query",
                        "required": True,
                        "schema": {"type": "integer", "minimum": 1, "maximum": 50},
                    }
                ],
            )
        },
        "/gadgets": {"get": list_operation("listGadgets", "List gadgets")},
    },
}
BIG_QUERY = Query(
    id=BIG_TASK,
    workload="w-big",
    doc=BIG_DOC,
    style="llm",
    text="list the widgets",
    gold=(GoldOp(method="GET", path="/widgets", files=(BIG_DOC,), equivalents=()),),
    gold_pointer=None,
    author="annotator-1",
    scope=(BIG_DOC,),
    quartile=1,
)


def test_plan_for_a_w_big_task_whose_document_sits_only_in_the_w_big_directory_succeeds(tmp_path):
    (tmp_path / "w-guru").mkdir()
    (tmp_path / "w-guru" / DOC).write_text(json.dumps(DOCUMENT) + "\n", encoding="utf-8")
    (tmp_path / "w-big").mkdir()
    (tmp_path / "w-big" / BIG_DOC).write_text(json.dumps(BIG_DOCUMENT) + "\n", encoding="utf-8")
    harnesses = load_harnesses(tmp_path)
    state = random.getstate()
    random.seed(SEED)
    try:
        built = harnesses["w-big"].build_gold_request(
            Phase0Task(BIG_TASK, BIG_DOC, ("GET", "/widgets"), "list the widgets")
        )
    finally:
        random.setstate(state)
    request = {
        "method": built["method"],
        "path": built["path"],
        "params": {group: built[group] for group in PARAMETER_GROUPS if group in built},
        "body": built.get("body"),
    }
    grader = PlanGrader(load_phase_0(tmp_path), {BIG_TASK: BIG_QUERY}, harnesses)

    grade = grader.grade(AgentOutcome(CELL, MODEL, BIG_TASK, WITHIN_8, json.dumps({"requests": [request]})))

    assert (grade.is_success, grade.succeeds_at(8), grade.succeeds_at(15), grade.selected, grade.gold) == (
        True,
        True,
        True,
        1,
        1,
    )
