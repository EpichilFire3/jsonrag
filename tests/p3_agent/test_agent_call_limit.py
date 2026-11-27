"""The agent loop's 15-call limit, error calls, whole-spec's size limit and the task's row (.epf3/spec/p3-agent-card.md,
Behaviour 8, 17 and 18, Failure 56; ticket #103 criteria 3 to 6).

The run stops an agent at 15 tool calls, each invocation counted once, several in one turn included. The 15th call's
result goes back, followed by a message that no more tool calls will be answered, and the agent gets one last turn to
return its plan. When one turn crosses 15, the calls up to the 15th are answered and the rest refused with that message.
The message is sent only after the 15th call. Tool calls in the last turn are not answered, the loop ends and the task
has no plan. An error call counts toward the limit like any other. whole-spec runs only on a specification of at most
30,000 o200k_base tokens and is n/a elsewhere, making no call. The row carries the task's tool calls, LLM calls, tokens,
cost and providers; append_row writes one line per row.

The answered calls are AgentRow.calls and the refused ones refused_calls (ledger ruling 4); the row's tokens and cost are
totals over the task's LLM calls (ruling 5). Each test runs one kennel task through run_agent_task with a scripted model
whose replies each report 12 prompt tokens, 3 output tokens and USD 0.25 from DeepInfra.
"""

import json

import pytest
from agent_fixtures import (
    DEEPSEEK,
    DOG_ID,
    FIND_ARGUMENTS,
    MISSING_POINTER,
    PLAN,
    UNKNOWN_ID,
    ScriptedModel,
    contents_from,
    find_calls,
    run_task,
    tool_contents,
)

from p3_agent.agent_task import LIMIT_MESSAGE, AgentRow, CallRecord, append_row

FIFTEEN_SINGLE_TURNS = [find_calls(1)] * 15
UNKNOWN_CALL = ("get_operation", json.dumps({"id": UNKNOWN_ID}))
SEARCH_ARGUMENTS = '{"query": "microchip"}'

# (turns before the plan, (answered calls, refused calls, LLM calls, outcome))
CALL_COUNTS = [
    pytest.param([], (0, 0, 1, "plan"), id="no-tool-calls"),
    pytest.param([find_calls(14)], (14, 0, 2, "plan"), id="fourteen-in-one-turn"),
    pytest.param([find_calls(15)], (15, 0, 2, "plan"), id="fifteen-in-one-turn"),
    pytest.param([find_calls(16)], (15, 1, 2, "plan"), id="sixteen-in-one-turn"),
    pytest.param([find_calls(13), find_calls(4)], (15, 2, 3, "plan"), id="thirteen-then-four"),
    pytest.param(FIFTEEN_SINGLE_TURNS, (15, 0, 16, "plan"), id="fifteen-single-turns"),
]

# (turns before the plan, the model call that follows the 15th result)
FIFTEENTH_LANDINGS = [
    pytest.param(FIFTEEN_SINGLE_TURNS, 15, id="fifteenth-in-its-own-turn"),
    pytest.param([find_calls(15)], 1, id="fifteenth-in-a-turn-of-fifteen"),
]

# (turns before the plan, the model call whose prompt is read)
BEFORE_THE_LIMIT = [
    pytest.param(FIFTEEN_SINGLE_TURNS, 14, id="prompt-after-fourteen-single-calls"),
    pytest.param([find_calls(14)], 1, id="prompt-after-fourteen-in-one-turn"),
    pytest.param([], 0, id="first-prompt"),
]

# (cell, tool called, arguments text)
ERROR_CALLS = [
    pytest.param("explicit", "get_operation", json.dumps({"id": UNKNOWN_ID}), id="unknown-operation-id"),
    pytest.param("explicit", "expand_ref", json.dumps({"pointer": MISSING_POINTER}), id="unresolvable-pointer"),
    pytest.param("explicit", "get_operation", '{"id": ', id="unparseable-arguments"),
    pytest.param("retriever-tool", "get_operation", json.dumps({"id": DOG_ID}), id="tool-the-cell-lacks"),
]


def build_row(task, outcome, plan):
    """A finished hybrid row of the kennel task, every field given."""
    return AgentRow(
        task=task,
        cell="hybrid",
        model=DEEPSEEK,
        outcome=outcome,
        plan=plan,
        calls=(CallRecord(name="find_operations", arguments=FIND_ARGUMENTS, is_error=False),),
        refused_calls=0,
        llm_calls=2,
        prompt_tokens=24,
        output_tokens=6,
        cost=0.5,
        providers=("DeepInfra",),
        seconds=1.5,
    )


@pytest.mark.parametrize(("turns", "expected"), CALL_COUNTS)
def test_agent_call_counts_at_the_limit(turns, expected, kennels_index):
    row = run_task(ScriptedModel(*turns, PLAN), "explicit", kennels_index)
    assert (len(row.calls), row.refused_calls, row.llm_calls, row.outcome) == expected


@pytest.mark.parametrize(("turns", "following"), FIFTEENTH_LANDINGS)
def test_limit_message_follows_the_fifteenth_call_result(turns, following, kennels_index):
    model = ScriptedModel(*turns, PLAN)
    run_task(model, "explicit", kennels_index)
    after = contents_from(model.received[following].messages, "call-15")
    assert any(LIMIT_MESSAGE in content for content in after) is True


@pytest.mark.parametrize(("turns", "prompt"), BEFORE_THE_LIMIT)
def test_limit_message_is_not_sent_before_the_fifteenth_call(turns, prompt, kennels_index):
    model = ScriptedModel(*turns, PLAN)
    run_task(model, "explicit", kennels_index)
    assert [LIMIT_MESSAGE in message.content for message in model.received[prompt].messages].count(True) == 0


def test_agent_last_turn_reply_is_its_plan(kennels_index):
    row = run_task(ScriptedModel(*FIFTEEN_SINGLE_TURNS, PLAN), "explicit", kennels_index)
    assert (row.outcome, row.plan) == ("plan", PLAN)


def test_tool_calls_in_the_last_turn_are_not_answered(kennels_index):
    model = ScriptedModel(*FIFTEEN_SINGLE_TURNS, find_calls(1))
    row = run_task(model, "explicit", kennels_index)
    assert (row.outcome, row.plan, len(model.received)) == ("no plan", None, 16)


def test_calls_past_the_fifteenth_in_one_turn_are_refused_with_the_limit_message(kennels_index):
    model = ScriptedModel(find_calls(13), find_calls(4), PLAN)
    run_task(model, "explicit", kennels_index)
    messages = model.received[2].messages
    refusals = tool_contents(messages, "call-16") + tool_contents(messages, "call-17")
    assert [LIMIT_MESSAGE in refusal for refusal in refusals] == [True, True]


def test_call_before_the_fifteenth_in_a_crossing_turn_is_answered(kennels_index):
    model = ScriptedModel(find_calls(13), find_calls(4), PLAN)
    run_task(model, "explicit", kennels_index)
    answers = tool_contents(model.received[2].messages, "call-14")
    assert [LIMIT_MESSAGE in answer for answer in answers] == [False]


def test_error_calls_count_toward_the_limit(kennels_index):
    row = run_task(ScriptedModel([UNKNOWN_CALL] * 16, PLAN), "explicit", kennels_index)
    assert (len(row.calls), row.refused_calls, {record.is_error for record in row.calls}) == (15, 1, {True})


@pytest.mark.parametrize(("cell", "name", "arguments"), ERROR_CALLS)
def test_error_call_is_recorded_as_an_error(cell, name, arguments, kennels_index):
    row = run_task(ScriptedModel([(name, arguments)], PLAN), cell, kennels_index)
    assert row.calls == (CallRecord(name=name, arguments=arguments, is_error=True),)


def test_whole_spec_over_the_token_limit_is_not_run(archive_index):
    model = ScriptedModel()
    row = run_task(model, "whole-spec", archive_index)
    assert (row.outcome, row.llm_calls, len(model.received)) == ("n/a", 0, 0)


def test_whole_spec_within_the_token_limit_runs(kennels_index):
    row = run_task(ScriptedModel(PLAN), "whole-spec", kennels_index)
    assert (row.outcome, row.plan) == ("plan", PLAN)


def test_row_records_each_tool_call(kennels_index):
    turn = [("find_operations", FIND_ARGUMENTS), ("search_text", SEARCH_ARGUMENTS)]
    row = run_task(ScriptedModel(turn, PLAN), "explicit", kennels_index)
    assert row.calls == (
        CallRecord(name="find_operations", arguments=FIND_ARGUMENTS, is_error=False),
        CallRecord(name="search_text", arguments=SEARCH_ARGUMENTS, is_error=False),
    )


def test_row_totals_the_task_tokens_and_cost(kennels_index):
    row = run_task(ScriptedModel(find_calls(2), PLAN), "explicit", kennels_index)
    assert (row.prompt_tokens, row.output_tokens, row.cost, set(row.providers)) == (
        24,
        6,
        pytest.approx(0.5),
        {"DeepInfra"},
    )


def test_append_row_writes_one_line_per_row(tmp_path):
    path = tmp_path / "rows.jsonl"
    append_row(path, build_row("task-kennel-001", "plan", PLAN))
    append_row(path, build_row("task-kennel-002", "no plan", None))
    lines = path.read_text(encoding="utf-8").splitlines()
    assert [("task-kennel-001" in line, "task-kennel-002" in line) for line in lines] == [(True, False), (False, True)]
