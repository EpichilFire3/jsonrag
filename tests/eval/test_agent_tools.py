"""The tools of the P3 agent run (jsonrag_eval.agent_run.run_agent): it offers the model the ten tools it offered before
the tools preset went to seven, so the run stays replicable.

Ticket #192 criterion 2: "Given the P3 agent run (eval `agent_run`), when it lists and calls tools, then it is offered
the same ten tools as before #183's default change." The ten are the four measured tools and the six of the schema set
(tests/retriever/test_tool_specs.py); spec item 9's preset of seven keeps three of the six (aggregate, search and
list_values), so `get` is one of the three the preset leaves out.

The model is the external boundary (the AgentModel protocol): a scripted one that keeps the tools and the messages of
every call. On its first call it asks for the `get` tool on a component whose one property name is a marker; on every
later call it answers at once. The toolbox is the product's own retriever over a small OpenAPI document, built with the
hash embedder the root conftest puts in place of the default. Every reply costs nothing, far under the limit.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag_eval.agent_run import Question, run_agent
from jsonrag_eval.pinned import Completion, ToolCall, Usage

DEEPSEEK = "deepseek/deepseek-v4.1-flash"
SENT_AT = "2026-12-11T09:00:00+00:00"
LIMIT = 2.0
SEED = 20261211
MARKER = "collarZanzibarTag"
COLLAR = "/components/schemas/Collar"

SHELTER = {
    "openapi": "3.0.3",
    "info": {"title": "Shelter API", "version": "1.0.0"},
    "paths": {
        "/kennels": {
            "get": {
                "operationId": "listKennels",
                "summary": "List every kennel",
                "responses": {"200": {"description": "The kennels"}},
            }
        },
        "/dogs/{dogId}": {
            "get": {
                "operationId": "getDog",
                "summary": "Fetch one dog",
                "parameters": [{"name": "dogId", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "The dog"}},
            }
        },
    },
    "components": {"schemas": {"Collar": {"type": "object", "properties": {MARKER: {"type": "string"}}}}},
}

# The four measured tools and the six of the schema set (tests/retriever/test_tool_specs.py MEASURED and SCHEMA).
TEN_TOOLS = [
    "aggregate",
    "expand",
    "expand_ref",
    "find_operations",
    "get",
    "get_operation",
    "list_values",
    "search",
    "search_options",
    "search_text",
]

SAMPLE = (Question(id="q1", template="T01", text="q1"),)


def reply(content, tool_calls, finish_reason):
    return Completion(
        content=content,
        model=DEEPSEEK,
        provider="DeepInfra",
        usage=Usage(prompt_tokens=12, output_tokens=3, reasoning_tokens=None, cost=0.0),
        tool_calls=tool_calls,
        finish_reason=finish_reason,
        sent_at=SENT_AT,
        duration_seconds=0.5,
        attempts=1,
        from_cache=False,
    )


class GetsTheCollarFirst:
    """An AgentModel that asks for `get` on the Collar component on its first call and answers on every later one,
    keeping the tools and the messages of each call."""

    def __init__(self):
        self.tools = []
        self.messages = []

    def call(self, messages, tag="", tools=()):
        self.tools.append([spec.name for spec in tools])
        self.messages.append(repr(list(messages)))
        if len(self.messages) == 1:
            call = ToolCall(id="call-1", name="get", arguments=json.dumps({"pointer": COLLAR}))
            return reply("", (call,), "tool_calls")
        return reply("The answer is 42", (), "stop")


@pytest.fixture
def model(no_hosted_endpoint):
    """The scripted model after the one-question run over the shelter document."""
    retriever = OpenAPI30Retriever(json.dumps(SHELTER))
    scripted = GetsTheCollarFirst()
    run_agent(scripted, lambda question: retriever, SAMPLE, lambda question, answer: False, seed=SEED, limit=LIMIT)
    return scripted


def test_agent_run_offers_the_model_the_ten_tools(model):
    assert sorted(model.tools[0]) == TEN_TOOLS


def test_agent_run_answers_a_call_of_a_tool_the_seven_tool_preset_leaves_out(model):
    # The arrangement: the marker reaches the model only through the answer of the `get` call.
    assert (len(model.messages) >= 2, MARKER in model.messages[0]) == (True, False)
    assert MARKER in model.messages[1]
