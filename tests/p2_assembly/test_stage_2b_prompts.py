"""The prompts stage 2b sends (.spec/p2-assembly-card.md, Behaviour 19; ticket criterion: given a request or factual
task, when its prompt is built, then it uses the prompt fixed for that task kind and does not explain the serialisation).

Request tasks use phase 0's prompt unchanged. Factual tasks use one fixed prompt asking for {"answer": <value>}, whose
system turn is prompts.FACTUAL_SYSTEM (tests/p2_assembly/test_stage_2b_factual_prompt.py checks its wording), so every
call of a factual task opens with that system turn, in every cell, and no call of a request task carries it. Neither
prompt explains the serialisation, so no system turn the stage sends names it: the words checked are those of the
factual prompt test, "quote", "serialis", "serializ" and the six serialisations' names. A user turn carries the
operation's render, whose own text may hold any word, so only system turns are checked.

The calls are stage_2b.list_calls over the committed plan and its inventory (gate_inputs, tests/p2_assembly/
conftest.py); a call's messages are what it sends to each model. A task is matched to its calls by its id
(factual_tasks.derive_task_id).
"""

import pytest

from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.prompts import FACTUAL_SYSTEM
from p2_assembly.stage_2b import list_calls

SERIALISATION_WORDS = [
    pytest.param("quote", id="quotes"),
    pytest.param("serialis", id="serialisation"),
    pytest.param("serializ", id="serialization"),
    pytest.param("pretty", id="pretty"),
    pytest.param("minified", id="minified"),
    pytest.param("ts-like", id="ts-like"),
    pytest.param("typescript", id="typescript"),
    pytest.param("yaml", id="yaml"),
    pytest.param("flat-paths", id="flat-paths"),
]


@pytest.fixture(scope="module")
def list_plan_calls(gate_inputs):
    """Every call of the six-cell stage over the committed plan, with the ids of its factual tasks."""
    calls = list_calls(gate_inputs.plan, gate_inputs.inventory)
    factual = {derive_task_id(task) for task in gate_inputs.plan.factual_tasks}
    return calls, factual


def test_every_factual_call_opens_with_the_factual_system_turn(list_plan_calls):
    calls, factual = list_plan_calls
    opening = {(call.messages[0].role, call.messages[0].content) for call in calls if call.task in factual}
    assert opening == {("system", FACTUAL_SYSTEM)}


def test_no_request_call_carries_the_factual_system_turn(list_plan_calls):
    calls, factual = list_plan_calls
    carrying = [
        call.id
        for call in calls
        if call.task not in factual and any(message.content == FACTUAL_SYSTEM for message in call.messages)
    ]
    assert carrying == []


@pytest.mark.parametrize("word", SERIALISATION_WORDS)
def test_no_system_turn_of_stage_2b_names_the_serialisation(word, list_plan_calls):
    calls, _ = list_plan_calls
    system_turns = {message.content for call in calls for message in call.messages if message.role == "system"}
    assert sorted(turn for turn in system_turns if word in turn.lower()) == []
