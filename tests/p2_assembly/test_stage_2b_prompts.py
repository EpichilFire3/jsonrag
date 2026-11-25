"""The prompts stage 2b sends (.spec/p2-assembly-card.md, Behaviour 19; ticket criterion: given a request or factual
task, when its prompt is built, then it uses the prompt fixed for that task kind and does not explain the serialisation).

Request tasks use phase 0's prompt unchanged. Factual tasks use one fixed prompt asking for {"answer": <value>}, whose
system turn is prompts.FACTUAL_SYSTEM, so every
call of a factual task opens with that system turn, in every cell, and no call of a request task carries it. Neither
prompt explains the serialisation, so no system turn the stage sends names it, and neither does the factual user
turn's template, prompts.FACTUAL_USER, which every factual call sends (requirement 19; decision D10; ticket #65). The
words checked are "quote" (quotes, quoted, unquoted), "serialis", "serializ" and the six serialisations' names:
pretty, minified, ts-like (and TypeScript), yaml and flat-paths, in any case. A user turn carries the operation's
render, whose own text may hold any word, so of the user turns only the factual template is checked. The prompt's own
three rules (yes or no, a declared type, default, minimum and maximum) are its wording, which no test fixes.

The calls are stage_2b.list_calls over the hand plan and its inventory (gate_inputs, tests/p2_assembly/
conftest.py); a call's messages are what it sends to each model. A task is matched to its calls by its id
(factual_tasks.derive_task_id).
"""

import pytest

from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.prompts import FACTUAL_SYSTEM, FACTUAL_USER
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
    """Every call of the six-cell stage over the hand plan, with the ids of its factual tasks."""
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
def test_no_prompt_text_of_stage_2b_names_the_serialisation(word, list_plan_calls):
    calls, _ = list_plan_calls
    system_turns = {message.content for call in calls for message in call.messages if message.role == "system"}
    assert sorted(turn for turn in system_turns | {FACTUAL_USER} if word in turn.lower()) == []
