"""What a client of the MCP server sees: the tools, the answers of their calls and the instructions (MVP spec, Behaviour
24 and 25, Failure 46, Addendum 1 requirements 57 and 60).

Each case goes through the SDK's own client, connected in this process to the server's list-tools and call-tool
handlers.
"""

import asyncio
import json

import pytest
from langchain_fixtures import AGGREGATE, CARD, FIND_UNIT, StandInRetriever
from langchain_middleware_fixtures import CrowdedRetriever, ReefRetriever
from mcp_fixtures import call, count, list_tools, read_answer, saved_builds, talk

from jsonrag import OpenAPI30Retriever
from jsonrag.integrations.mcp import build_server
from jsonrag.tools import ToolAnswer

FIND_UNIT_ROW = ("find_unit", FIND_UNIT.description, FIND_UNIT.parameters)
AGGREGATE_ROW = ("aggregate", AGGREGATE.description, AGGREGATE.parameters)


@pytest.fixture(scope="module")
def pets():
    return OpenAPI30Retriever(saved_builds.PETS_TEXT)


@pytest.mark.parametrize(
    ("options", "specs"),
    [
        pytest.param({}, [FIND_UNIT_ROW], id="measured-set-by-default"),
        pytest.param({"schema_tools": True}, [AGGREGATE_ROW, FIND_UNIT_ROW], id="schema-set-too"),
    ],
)
def test_listed_tools_are_the_specs_as_the_retriever_gave_them(options, specs):
    tools = list_tools(build_server(StandInRetriever(), **options))
    rows = [(tool.name, tool.description, tool.input_schema) for tool in tools if tool.name != "retrieve"]
    assert sorted(rows, key=lambda row: row[0]) == specs


def test_retrieve_takes_a_query_and_nothing_else():
    (tool,) = [tool for tool in list_tools(build_server(StandInRetriever())) if tool.name == "retrieve"]
    properties = tool.input_schema["properties"]
    assert (list(properties), properties["query"]["type"], tool.input_schema["required"]) == (
        ["query"],
        "string",
        ["query"],
    )


@pytest.mark.parametrize(
    "query",
    [
        pytest.param("Where does coral grow?", id="question"),
        # What a retrieval gate would answer no to.
        pytest.param("Thanks, bye!", id="no-question"),
        pytest.param("", id="empty"),
        pytest.param('r\N{LATIN SMALL LETTER E WITH ACUTE}cif\n "outer" {zone}', id="accent-newline-and-quotes"),
    ],
)
def test_retrieve_answers_with_the_text_of_the_context(query):
    result = call(build_server(ReefRetriever()), "retrieve", {"query": query})
    assert read_answer(result) == (f"{CARD}\n\nReefs for: {query}", False)


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(None, id="no-arguments"),
        pytest.param({}, id="query-missing"),
        pytest.param({"query": None}, id="null"),
        pytest.param({"query": 5}, id="number-for-string"),
        pytest.param({"query": ["coral"]}, id="list-for-string"),
        pytest.param({"text": "coral"}, id="another-name"),
        pytest.param({"query": "coral", "budget": 400}, id="argument-of-the-python-call"),
        pytest.param({"query": "coral", "zone": None}, id="unknown-key-beside-the-query"),
    ],
)
def test_retrieve_with_other_arguments_is_an_error_answer_and_the_retriever_is_not_called(arguments):
    retriever = ReefRetriever()
    text, is_error = read_answer(call(build_server(retriever), "retrieve", arguments))
    assert ("query" in text, is_error, retriever.asked, retriever.called) == (True, True, [], []), text


def test_call_after_a_refused_retrieve_is_answered():
    async def ask_twice(client):
        return [await client.call_tool("retrieve", {}), await client.call_tool("retrieve", {"query": "coral"})]

    refused, answered = talk(build_server(ReefRetriever()), ask_twice)
    assert (refused.is_error, read_answer(answered)) == (True, (f"{CARD}\n\nReefs for: coral", False))


@pytest.mark.parametrize(
    ("sent", "received"),
    [
        pytest.param({"query": "coral", "zone": "lagoon"}, {"query": "coral", "zone": "lagoon"}, id="valid"),
        pytest.param({"query": 5, "depth": "3"}, {"query": 5, "depth": "3"}, id="wrong-types"),
        pytest.param({"query": None, "sea colour": {"not": []}}, {"query": None, "sea colour": {"not": []}}, id="odd"),
        pytest.param({"name": "a", "arguments": {"b": 1}}, {"name": "a", "arguments": {"b": 1}}, id="protocol-names"),
        pytest.param({}, {}, id="empty"),
        pytest.param(None, {}, id="none"),
    ],
)
def test_arguments_reach_the_retriever_as_the_client_sent_them(sent, received):
    text, is_error = read_answer(call(build_server(StandInRetriever()), "find_unit", sent))
    assert (json.loads(text), is_error) == ({"name": "find_unit", "arguments": received}, False)


@pytest.mark.parametrize(
    ("schema_tools", "answer"),
    [
        pytest.param(True, ("lagoon: 3", False), id="on"),
        pytest.param(False, ("No enabled tool is named aggregate", True), id="off"),
    ],
)
def test_schema_tool_is_answered_only_when_the_schema_set_is_offered(schema_tools, answer):
    server = build_server(ReefRetriever(), schema_tools=schema_tools)
    assert read_answer(call(server, "aggregate", {"group_by": "zone"})) == answer


@pytest.mark.parametrize(
    ("name", "text"),
    [
        # The text has no word that says error: only the answer's mark does.
        pytest.param("find_unit", "There is no reef Atlantis;\n  the reefs are Outer and Inner", id="tool-that-fails"),
        pytest.param("find_wreck", "No enabled tool is named find_wreck", id="name-no-tool-has"),
    ],
)
def test_error_answer_has_the_retrievers_text_and_the_error_flag(name, text):
    retriever = StandInRetriever(answers={"find_unit": ToolAnswer(text, True)})
    assert read_answer(call(build_server(retriever), name, {"query": "Atlantis"})) == (text, True)


def test_answer_that_reads_like_an_error_is_not_flagged():
    text = 'Error: codes of the reef survey\n  atoll.json#/reefs/0/zones~1outer  {"code": 12}\n'
    retriever = StandInRetriever(answers={"find_unit": ToolAnswer(text, False)})
    assert read_answer(call(build_server(retriever), "find_unit", {"query": "codes"})) == (text, False)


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
    own = pets.call_tool(name, arguments)
    result = call(build_server(pets, schema_tools=True), name, arguments)
    assert read_answer(result) == (own.text, True)


def test_retrieve_the_retriever_refuses_is_its_own_error_text(pets):
    # A budget of the card alone is accepted at the build, and holds no result.
    retriever = OpenAPI30Retriever(saved_builds.PETS_TEXT, budget=count(pets.card))
    with pytest.raises(ValueError, match="(?i)budget") as own:
        retriever.retrieve(saved_builds.QUERY)
    text, is_error = read_answer(call(build_server(retriever), "retrieve", {"query": saved_builds.QUERY}))
    assert (str(own.value) in text, is_error) == (True, True), text


@pytest.mark.parametrize(
    "card",
    [
        pytest.param(CARD, id="short-card"),
        # One client cuts instructions at 4,096 characters; the server gives the whole card.
        pytest.param("\n".join([CARD, *["- a reef of the outer atoll"] * 200]), id="card-over-4096-characters"),
    ],
)
def test_instructions_say_to_call_retrieve_first_and_then_give_the_card(card):
    retriever = StandInRetriever()
    retriever.card = card

    async def read_instructions(client):
        return client.instructions

    before, found, _ = talk(build_server(retriever), read_instructions).partition(card)
    assert (found == card, "retrieve" in before, "first" in before.lower()) == (True, True, True), before


def test_overlapping_calls_do_not_overlap_in_the_retriever():
    retriever = CrowdedRetriever()

    async def ask_at_once(client):
        return await asyncio.gather(
            client.call_tool("retrieve", {"query": "coral"}),
            client.call_tool("find_unit", {"query": "coral"}),
            client.call_tool("retrieve", {"query": "walls"}),
            client.call_tool("find_unit", {"query": "walls"}),
        )

    results = talk(build_server(retriever), ask_at_once)
    assert [read_answer(result) for result in results] == [
        (f"{CARD}\n\nReefs for: coral", False),
        ("Coral garden", False),
        (f"{CARD}\n\nReefs for: walls", False),
        ("Coral garden", False),
    ]
    assert not retriever.overlapped.is_set()
