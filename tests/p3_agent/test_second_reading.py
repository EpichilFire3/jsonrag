"""Addendum 11's second reading (.epf3/spec/p3-agent-card.md, Addendum 11): the repair parser's readings, one case per
reading, and the two grader fixes, each against phase 0's grader on a hand document.

The document has GET /owners with a required integer query parameter `limit`, and Flickr's shape: GET
"/rest?method=pets.get" whose method rides in the path, with a required integer query parameter `id`. The hand task's
gold operations are those two. Phase 0's own harness grades; the selftest builds the valid requests."""

import json
import random

import pytest

from jsonrag_eval.queries import GoldOp, Query
from p2_assembly.phase_0 import Phase0Task, load_phase_0
from p3_agent.plan_grading import AgentOutcome, PlanGrader
from p3_agent.second_reading import FixedPlanGrader, RepairedPlanGrader, is_placeholder, read_reply

DOC = "guru-second.json"
TASK = "guru-0002"
SEED = 20261130
GROUPS = ("path_params", "query", "headers", "cookies")
INTEGER = {"type": "integer", "minimum": 1}


def operation(operation_id, name):
    return {
        "operationId": operation_id,
        "parameters": [{"name": name, "in": "query", "required": True, "schema": INTEGER}],
        "responses": {"200": {"description": "ok"}},
    }


DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Second reading", "version": "1.0.0"},
    "paths": {
        "/owners": {"get": operation("listOwners", "limit")},
        "/rest?method=pets.get": {"get": operation("getPet", "id")},
    },
}
QUERY = Query(
    id=TASK,
    workload="w-guru",
    doc=DOC,
    style="llm",
    text="list the owners and get the pet",
    gold=(
        GoldOp(method="GET", path="/owners", files=(DOC,), equivalents=()),
        GoldOp(method="GET", path="/rest?method=pets.get", files=(DOC,), equivalents=()),
    ),
    gold_pointer=None,
    author="annotator-1",
    scope=(DOC,),
    quartile=1,
)
PLAN = {
    "requests": [
        {"method": "GET", "path": "/owners", "params": {"query": {"limit": 5}}, "body": None},
        {"method": "GET", "path": "/rest?method=pets.get", "params": {"query": {"id": 7}}, "body": None},
    ]
}
TEXT = json.dumps(PLAN)

READINGS = [
    pytest.param(TEXT, "as sent", id="as-sent"),
    pytest.param(f"```json\n{TEXT}\n```", "as sent", id="one-fence-is-phase-0s-own"),
    pytest.param(f"Here is the plan:\n```json\n{TEXT}\n```\nDone.", "extracted", id="prose-around-a-fence"),
    pytest.param(f"Call GET /owners/{{owner}} first.\n{TEXT}", "extracted", id="a-prose-brace-before-the-plan"),
    pytest.param(f"{TEXT}\nThen call /rest/{{id}} again.", "extracted", id="a-prose-brace-after-the-plan"),
    pytest.param(TEXT[:-2], "closed", id="closers-missing-at-the-end"),
    pytest.param(TEXT.replace("null}]}", "null]}"), "closer inserted", id="one-brace-short-inside"),
    pytest.param(TEXT.replace("5", "LIMIT_VALUE"), "quoted", id="a-bare-placeholder-value"),
    pytest.param("I need the owner's id before I can plan this.", "prose only", id="prose-only"),
    pytest.param('{"requests": [{"method": "GET" "path"}]}', "unparseable", id="an-object-no-reading-parses"),
    pytest.param(None, "no reply", id="no-final-reply"),
]


@pytest.fixture(scope="module")
def phase_0(tmp_path_factory):
    root = tmp_path_factory.mktemp("second-corpus")
    (root / "w-guru").mkdir()
    (root / "w-guru" / DOC).write_text(json.dumps(DOCUMENT) + "\n", encoding="utf-8")
    return load_phase_0(root)


def grade(grader, plan):
    reply = plan if isinstance(plan, str) else json.dumps(plan)
    return grader.grade(AgentOutcome("hybrid", "openai/gpt-oss-20b", TASK, 2, reply)).succeeds_at(8)


def with_request(index, **update):
    requests = [dict(r) for r in PLAN["requests"]]
    requests[index] = {**requests[index], **update}
    return {"requests": requests}


@pytest.mark.parametrize(("reply", "reading"), READINGS)
def test_repair_parser_reads_each_reply_as_its_reading(phase_0, reply, reading):
    assert read_reply(phase_0, reply)[1] == reading


@pytest.mark.parametrize(("reply", "reading"), READINGS[:8])
def test_every_reading_that_parses_gives_back_the_plan_object(phase_0, reply, reading):
    text, _ = read_reply(phase_0, reply)
    assert "requests" in phase_0.parse(text)


def test_the_strict_grader_fails_a_plan_wrapped_in_prose_that_the_repaired_grader_passes(phase_0):
    wrapped = f"Here is the plan:\n```json\n{TEXT}\n```"
    assert (
        grade(PlanGrader(phase_0, {TASK: QUERY}), wrapped),
        grade(RepairedPlanGrader(phase_0, {TASK: QUERY}), wrapped),
    ) == (
        False,
        True,
    )


@pytest.mark.parametrize(
    ("value", "name", "expected"),
    [
        pytest.param("<owner_limit>", "limit", True, id="angle-brackets"),
        pytest.param("{limit}", "limit", True, id="braces"),
        pytest.param("{{limit}}", "limit", True, id="double-braces"),
        pytest.param("${LIMIT}", "limit", True, id="dollar-braces"),
        pytest.param("YOUR_LIMIT", "limit", True, id="your-prefix"),
        pytest.param("KID_USER_ID", "kidUserId", True, id="the-parameter-own-name"),
        pytest.param("ten", "limit", False, id="a-plain-word"),
        pytest.param(5, "limit", False, id="a-number"),
    ],
)
def test_placeholder_is_a_bracketed_name_a_your_prefix_or_the_parameters_own_name(value, name, expected):
    assert is_placeholder(value, name) is expected


@pytest.mark.parametrize(
    ("plan", "repaired", "fixed"),
    [
        pytest.param(PLAN, True, True, id="valid-plan-passes-both"),
        pytest.param(with_request(0, params={"query": {"limit": "{limit}"}}), False, True, id="placeholder-on-integer"),
        pytest.param(with_request(0, params={"query": {"limit": "ten"}}), False, False, id="wrong-value-stays-invalid"),
        pytest.param(with_request(0, params={"query": {}}), False, False, id="missing-required-stays-missing"),
        pytest.param(
            with_request(1, path="/rest", params={"query": {"method": "pets.get", "id": 7}}),
            False,
            True,
            id="bare-path-with-the-gold-query-string",
        ),
        pytest.param(
            with_request(1, path="/rest", params={"query": {"method": "pets.list", "id": 7}}),
            False,
            False,
            id="bare-path-with-another-method",
        ),
    ],
)
def test_grader_fixes_pass_placeholders_and_query_string_paths_and_nothing_else(phase_0, plan, repaired, fixed):
    queries = {TASK: QUERY}
    assert (grade(RepairedPlanGrader(phase_0, queries), plan), grade(FixedPlanGrader(phase_0, queries), plan)) == (
        repaired,
        fixed,
    )


def test_fixed_grader_leaves_pythons_global_random_as_it_found_it(phase_0):
    random.seed(SEED)
    expected = random.random()
    random.seed(SEED)
    grade(FixedPlanGrader(phase_0, {TASK: QUERY}), with_request(0, params={"query": {"limit": "<n>"}}))
    assert random.random() == expected


def test_the_selftest_request_the_fix_substitutes_from_is_one_phase_0_passes(phase_0):
    request = phase_0.build_gold_request(Phase0Task(TASK, DOC, ("GET", "/owners"), ""))
    reply = json.dumps({**{g: request[g] for g in GROUPS if g in request}, "method": "GET", "path": "/owners"})
    assert phase_0.is_valid(Phase0Task(TASK, DOC, ("GET", "/owners"), ""), reply)
