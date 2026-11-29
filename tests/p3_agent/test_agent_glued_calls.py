"""A tool call whose arguments do not parse, as the agent loop answers it and carries it back (P3 card Addendum 10).

Crusoe returns gemma's parallel calls as one call, `{"query": "a"}{"query": "b"}`, and refuses any later turn whose
history holds arguments that are not JSON. The call is one call that fails: it is answered from its own text with
requirement 56's error, counted and recorded as it arrived, and carried back in the history wrapped as
{"unparsable_arguments": "<the exact text>"}, never split or repaired. A call that parses goes back as received.
"""

import json

import pytest
from agent_fixtures import FIND_ARGUMENTS, PLAN, ScriptedModel, find_calls, run_task, tool_contents

GLUED = f'{FIND_ARGUMENTS}{{"query": "dog"}}'
UNPARSEABLE = [
    pytest.param(GLUED, id="objects-back-to-back"),
    pytest.param('{"query": ', id="cut-short"),
]


def assistant_calls(messages):
    """The tool calls of the last assistant message, as (id, arguments)."""
    message = [message for message in messages if message.role == "assistant"][-1]
    return [(call.id, call.arguments) for call in message.tool_calls]


def task_after(kennels_index, *turns):
    model = ScriptedModel(*turns, PLAN)
    return model, run_task(model, "explicit", kennels_index)


@pytest.mark.parametrize("arguments", UNPARSEABLE)
def test_unparseable_call_is_one_failed_call(arguments, kennels_index):
    model, row = task_after(kennels_index, [("find_operations", arguments)])
    answer = tool_contents(model.received[1].messages, "call-1")
    assert ([(call.arguments, call.is_error) for call in row.calls], "Invalid JSON" in answer[0]) == (
        [(arguments, True)],
        True,
    )


@pytest.mark.parametrize("arguments", UNPARSEABLE)
def test_unparseable_call_goes_back_wrapped(arguments, kennels_index):
    model, _ = task_after(kennels_index, [("find_operations", arguments)])
    assert assistant_calls(model.received[1].messages) == [("call-1", json.dumps({"unparsable_arguments": arguments}))]


def test_unparseable_call_counts_toward_the_limit(kennels_index):
    _, row = task_after(kennels_index, [*find_calls(14), ("find_operations", GLUED)])
    assert (len(row.calls), row.refused_calls, row.calls[-1].is_error) == (15, 0, True)


def test_parsing_call_goes_back_as_received(kennels_index):
    model, _ = task_after(kennels_index, [("find_operations", FIND_ARGUMENTS)])
    assert assistant_calls(model.received[1].messages) == [("call-1", FIND_ARGUMENTS)]


def test_only_the_unparseable_call_of_a_turn_is_wrapped(kennels_index):
    model, _ = task_after(kennels_index, [("find_operations", FIND_ARGUMENTS), ("find_operations", GLUED)])
    assert assistant_calls(model.received[1].messages) == [
        ("call-1", FIND_ARGUMENTS),
        ("call-2", json.dumps({"unparsable_arguments": GLUED})),
    ]
