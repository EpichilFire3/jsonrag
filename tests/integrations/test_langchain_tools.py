"""The LangChain tools made from a built retriever: which tools, what each carries, and what a call sends and
answers.
"""

import asyncio
import copy
import json

import pytest
from langchain.agents import create_agent
from langchain_core.messages import AIMessage
from langchain_fixtures import (
    AGGREGATE,
    FIND_UNIT,
    ORDERS,
    PETS,
    ScriptedChatModel,
    StandInRetriever,
    enter_specs,
    write_document,
)

from jsonrag.integrations.langchain import retriever_tools
from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.tools import ToolAnswer

CALL_ID = "call-7"


@pytest.fixture(scope="module")
def pets():
    return OpenAPI30Retriever(json.dumps(PETS))


def call(tools, name, arguments):
    """The tool message of one call, made the way an agent makes it. The arguments are copied, so a test compares with
    what the model sent."""
    (tool,) = [tool for tool in tools if tool.name == name]
    return tool.invoke({"type": "tool_call", "id": CALL_ID, "name": name, "args": copy.deepcopy(arguments)})


def test_schema_set_on_gives_every_spec_as_the_retriever_gave_it():
    tools = retriever_tools(StandInRetriever(), schema=True)
    assert sorted(((tool.name, tool.description, tool.args_schema) for tool in tools), key=lambda row: row[0]) == [
        ("aggregate", AGGREGATE.description, AGGREGATE.parameters),
        ("find_unit", FIND_UNIT.description, FIND_UNIT.parameters),
    ]


def test_defaults_give_the_measured_set_alone():
    tools = retriever_tools(StandInRetriever())
    assert [tool.name for tool in tools] == ["find_unit"]


def test_defaults_on_a_built_retriever_give_its_measured_tools(pets):
    tools = retriever_tools(pets)
    # The preset's seven: the measured four, and search, aggregate and list_values.
    assert sorted(tool.name for tool in tools) == [
        "aggregate",
        "expand_ref",
        "find_operations",
        "get_operation",
        "list_values",
        "search",
        "search_text",
    ]


def test_model_is_offered_the_tools_the_retriever_declares():
    model = ScriptedChatModel(replies=[AIMessage("Hello.")])
    agent = create_agent(model, retriever_tools(StandInRetriever(), schema=True))
    agent.invoke({"messages": [("user", "Hi")]})
    assert sorted(tool["function"]["name"] for tool in model.offered[0]) == ["aggregate", "find_unit"]


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param({}, id="required-key-missing"),
        pytest.param({"query": 5}, id="number-for-string"),
        pytest.param({"query": "coral", "depth": "3"}, id="numeric-string-for-integer"),
        pytest.param({"query": None}, id="null"),
        pytest.param({"query": ""}, id="empty-string"),
        pytest.param({"query": "coral", "zone": "abyss"}, id="value-outside-the-enum"),
        pytest.param({"query": "coral", "sea colour": "blue"}, id="unknown-key"),
        pytest.param({"query": {"any": ["coral", {"not": []}]}}, id="nested-for-string"),
        # Keys that name a parameter somewhere between the model and call_tool.
        pytest.param({"query": "coral", "config": "wide"}, id="key-config"),
        pytest.param({"query": "coral", "run_manager": "wide"}, id="key-run-manager"),
        pytest.param({"query": "coral", "self": "wide"}, id="key-self"),
        pytest.param({"name": "coral", "arguments": {"query": "coral"}}, id="keys-name-and-arguments"),
    ],
)
def test_arguments_reach_the_retriever_as_the_model_sent_them(arguments):
    message = call(retriever_tools(StandInRetriever()), "find_unit", arguments)
    assert json.loads(message.content)["arguments"] == arguments


def test_async_call_passes_the_arguments_as_the_model_sent_them():
    # A number for a string, and keys that name a parameter somewhere between the model and call_tool.
    arguments = {"query": 5, "config": "wide", "run_manager": "wide"}
    (tool,) = retriever_tools(StandInRetriever())
    message = asyncio.run(tool.arun(copy.deepcopy(arguments), tool_call_id=CALL_ID))
    assert json.loads(message.content) == {"name": "find_unit", "arguments": arguments}


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        pytest.param("find_unit", {"query": "coral"}, id="measured-set"),
        pytest.param("aggregate", {"group_by": "zone"}, id="schema-set"),
    ],
)
def test_call_reaches_the_retriever_under_its_own_name(name, arguments):
    message = call(retriever_tools(StandInRetriever(), schema=True), name, arguments)
    assert json.loads(message.content) == {"name": name, "arguments": arguments}


def test_answer_text_is_the_tool_message():
    # The text starts as an error would, and the answer is not marked as one.
    text = 'Error: codes of the reef survey\n  atoll.json#/reefs/0/zones~1outer  {"code": 12}\n'
    retriever = StandInRetriever(answers={"find_unit": ToolAnswer(text, False)})
    message = call(retriever_tools(retriever), "find_unit", {"query": "codes"})
    assert (message.content, message.status) == (text, "success")


def test_name_the_retriever_does_not_know_is_an_error_message():
    # The text has no word that says error: only the answer's mark does.
    text = "There is no tool find_unit; the tools are find_reef and get_reef"
    retriever = StandInRetriever(answers={"find_unit": ToolAnswer(text, True)})
    message = call(retriever_tools(retriever), "find_unit", {"query": "coral"})
    assert (message.content, message.status) == (text, "error")


def test_error_answer_of_an_async_call_is_an_error_message():
    text = "No reef is named Atlantis"
    (tool,) = retriever_tools(StandInRetriever(answers={"find_unit": ToolAnswer(text, True)}))
    message = asyncio.run(tool.arun({"query": "Atlantis"}, tool_call_id=CALL_ID))
    assert (message.content, message.status, message.tool_call_id) == (text, "error", CALL_ID)


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        pytest.param("get_operation", {}, id="invalid-arguments"),
        pytest.param("get_operation", {"id": "dropPet"}, id="unknown-id"),
        pytest.param("expand_ref", {"pointer": "/components/schemas/Missing"}, id="unknown-pointer"),
        pytest.param("get", {"pointer": "/components/schemas/Missing"}, id="unknown-pointer-in-the-schema-set"),
    ],
)
def test_call_the_built_retriever_cannot_answer_is_its_own_error_text(pets, name, arguments):
    own = pets.call_tool(name, arguments, schema=True)
    message = call(retriever_tools(pets, schema=True), name, arguments)
    assert (message.content, message.status) == (own.text, "error")


def test_agent_run_goes_on_after_an_error_answer():
    text = "No reef is named Atlantis"
    asks = AIMessage("", tool_calls=[{"name": "find_unit", "args": {"query": "Atlantis"}, "id": CALL_ID}])
    model = ScriptedChatModel(replies=[asks, AIMessage("There is no such reef.")])
    retriever = StandInRetriever(answers={"find_unit": ToolAnswer(text, True)})
    state = create_agent(model, retriever_tools(retriever)).invoke({"messages": [("user", "Where is Atlantis?")]})
    answer = model.received[1][-1]
    assert (answer.content, answer.status, answer.tool_call_id) == (text, "error", CALL_ID)
    assert state["messages"][-1].content == "There is no such reef."


def test_pointers_of_a_document_set_are_in_the_tool_message_unchanged(tmp_path, monkeypatch):
    enter_specs(tmp_path, monkeypatch)
    retriever = OpenAPI30Retriever([write_document("pets.json", PETS), write_document("orders.json", ORDERS)])
    message = call(retriever_tools(retriever, schema=True), "search", {"keyword": "adoption"})
    assert ("specs/pets.json#/paths/~1pets/get" in message.content, message.status) == (True, "success")
