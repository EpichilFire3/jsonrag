"""The seven agent cells (.epf3/spec/p3-agent-card.md, Behaviour 8 to 10; ticket #103 criteria 1 and 2).

implicit injects the spec card and the list before the model runs and has no tools; explicit has the four explicit tools
and no injection; card+tools injects the card and has the tools; hybrid injects card and list and has the tools;
retriever-tool has one tool taking one free-text query and returning the list implicit injects; whole-spec puts the whole
specification in the system prompt and has no tools; explicit-pointers is explicit with get_operation returning the
pointers render. No cell's fixed system prompt states a tool-call limit or explains the serialisation.

Each run is one kennel task through run_agent_task with a scripted model; what the model received on its first call is
the observation. The card and the list are marker strings (agent_fixtures.py), and the Kennel component's description
holds a word nothing else in the prompt does, so the prompt shows whether the whole specification was put in it.
"""

import json
import re

import pytest
from agent_fixtures import (
    CARD,
    COMPONENT_WORD,
    EXPLICIT_TOOL_NAMES,
    LIST_KENNELS_ID,
    PLAN,
    QUERY,
    ScriptedModel,
    build_list,
    prompt_text,
    run_task,
    tool_contents,
)

from p3_agent.cells import CELLS

SEVEN_CELLS = ["implicit", "explicit", "card+tools", "hybrid", "retriever-tool", "whole-spec", "explicit-pointers"]

# (cell, (spec card in the prompt, list for the task's query in the prompt, whole specification in the prompt))
INJECTIONS = [
    pytest.param("implicit", (True, True, False), id="implicit"),
    pytest.param("explicit", (False, False, False), id="explicit"),
    pytest.param("card+tools", (True, False, False), id="card+tools"),
    pytest.param("hybrid", (True, True, False), id="hybrid"),
    pytest.param("retriever-tool", (False, False, False), id="retriever-tool"),
    pytest.param("whole-spec", (False, False, True), id="whole-spec"),
    pytest.param("explicit-pointers", (False, False, False), id="explicit-pointers"),
]

TOOL_SETS = [
    pytest.param("implicit", [], id="implicit"),
    pytest.param("explicit", EXPLICIT_TOOL_NAMES, id="explicit"),
    pytest.param("card+tools", EXPLICIT_TOOL_NAMES, id="card+tools"),
    pytest.param("hybrid", EXPLICIT_TOOL_NAMES, id="hybrid"),
    pytest.param("whole-spec", [], id="whole-spec"),
    pytest.param("explicit-pointers", EXPLICIT_TOOL_NAMES, id="explicit-pointers"),
]

STATED_LIMIT = re.compile(
    r"\b(15|fifteen)\b|tool[- ]call limit|maximum number of (tool )?calls|at most \w+ (tool )?calls",
    re.IGNORECASE,
)
SERIALISATION_EXPLAINED = re.compile(
    r"unquoted|serialis|serializ|notation|without quotes|quotes (are )?(omitted|left out|dropped)",
    re.IGNORECASE,
)
MODEL_QUERY = "kennels near the river"


def test_cells_are_the_seven_screen_cells():
    assert sorted(CELLS) == sorted(SEVEN_CELLS)


@pytest.mark.parametrize(("cell", "expected"), INJECTIONS)
def test_cell_prompt_holds_exactly_what_the_cell_injects(cell, expected, kennels_index):
    model = ScriptedModel(PLAN)
    run_task(model, cell, kennels_index)
    prompt = prompt_text(model.received[0].messages)
    assert (CARD in prompt, build_list(QUERY) in prompt, COMPONENT_WORD in prompt) == expected


@pytest.mark.parametrize(("cell", "expected"), TOOL_SETS)
def test_cell_offers_exactly_its_tools(cell, expected, kennels_index):
    model = ScriptedModel(PLAN)
    run_task(model, cell, kennels_index)
    assert sorted(tool.name for tool in model.received[0].tools) == expected


def test_retriever_tool_cell_offers_one_tool_taking_one_query(kennels_index):
    model = ScriptedModel(PLAN)
    run_task(model, "retriever-tool", kennels_index)
    tools = model.received[0].tools
    assert (len(tools), sorted(tools[0].parameters["properties"])) == (1, ["query"])


def test_retriever_tool_returns_the_list_for_the_model_query(kennels_index):
    retriever = CELLS["retriever-tool"].tools[0]
    model = ScriptedModel([(retriever, json.dumps({"query": MODEL_QUERY}))], PLAN)
    run_task(model, "retriever-tool", kennels_index)
    answers = tool_contents(model.received[1].messages, "call-1")
    assert [build_list(MODEL_QUERY) in answer for answer in answers] == [True]


def test_explicit_pointers_get_operation_leaves_references_as_pointers(kennels_index):
    model = ScriptedModel([("get_operation", json.dumps({"id": LIST_KENNELS_ID}))], PLAN)
    run_task(model, "explicit-pointers", kennels_index)
    [answer] = tool_contents(model.received[1].messages, "call-1")
    assert ("components/schemas/Kennel" in answer, COMPONENT_WORD in answer) == (True, False)


@pytest.mark.parametrize("cell", SEVEN_CELLS)
def test_cell_system_prompt_states_no_tool_call_limit(cell):
    assert STATED_LIMIT.findall(CELLS[cell].system) == []


@pytest.mark.parametrize("cell", SEVEN_CELLS)
def test_cell_system_prompt_does_not_explain_the_serialisation(cell):
    assert SERIALISATION_EXPLAINED.findall(CELLS[cell].system) == []
