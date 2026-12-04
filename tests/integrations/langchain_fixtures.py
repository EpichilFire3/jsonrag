"""Shared by the LangChain integration's tests: a stand-in retriever, a fake chat model and two small OpenAPI documents
(MVP spec, Technical constraints).

The stand-in has the four members an integration may reach and no other, tool names and argument names that no shipped
retriever has, and pointers of the form `<document>#<pointer>`. It hands out copies of its specs, so a test compares
with the ones written here even when the integration changes what it was given.
"""

import copy
import importlib.util
import json
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import Field

from jsonrag.context import Context, Match
from jsonrag.tools import ToolAnswer, ToolSpec, ToolSpecs

# tests/retriever is on the path only when that directory was collected first, so the shared module is loaded by file.
_SPEC = importlib.util.spec_from_file_location(
    "retriever_document_set_fixtures", Path(__file__).parent.parent / "retriever" / "document_set_fixtures.py"
)
_DOCUMENT_SET_FIXTURES = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_DOCUMENT_SET_FIXTURES)
enter_specs = _DOCUMENT_SET_FIXTURES.enter_specs
write_document = _DOCUMENT_SET_FIXTURES.write_document

# Only the first holds "adoption".
PETS = _DOCUMENT_SET_FIXTURES.describe("Pets", "/pets", "adoption desk")
ORDERS = _DOCUMENT_SET_FIXTURES.describe("Orders", "/orders", "shipping desk")

CARD = "Reef atlas: 2 documents, 3 reefs"

FIND_UNIT = ToolSpec(
    name="find_unit",
    description="Find the reefs that match a query.\n  Each line of the answer starts with a pointer.",
    parameters={
        "title": "Reef query",
        "type": "object",
        "properties": {
            "query": {"type": "string", "title": "Query", "description": "What the reef is about", "minLength": 1},
            "zone": {"$ref": "#/$defs/zone"},
            "depth": {"type": "integer", "default": 10},
        },
        "required": ["query"],
        "additionalProperties": False,
        "$defs": {"zone": {"enum": ["lagoon", "fore reef"]}},
    },
)
AGGREGATE = ToolSpec(
    name="aggregate",
    description="Count the reefs by a key.",
    parameters={
        "type": "object",
        "properties": {"group_by": {"type": ["string", "null"]}},
        "required": ["group_by"],
    },
)


class StandInRetriever:
    """A built retriever with `find_unit` in the measured set and `aggregate` in the schema set.

    `contexts` gives the results of each (query, budget) it can be asked; any other is a KeyError. `answers` gives the
    answer of a tool by its name; a tool without one answers with the name and the arguments it got, as JSON."""

    def __init__(self, contexts=None, answers=None):
        self.card = CARD
        self._contexts = contexts or {}
        self._answers = answers or {}

    def retrieve(self, query, budget=None, *, types=None):
        results = self._contexts[(query, budget)]
        text = "\n\n".join([CARD, *(result.text for result in results)])
        return Context(text=text, tokens=sum(result.tokens for result in results) + 9, results=tuple(results))

    def tool_specs(self, *, measured=True, schema=True):
        return ToolSpecs(
            preset="hybrid",
            reply_reader="repair parser",
            measured=(copy.deepcopy(FIND_UNIT),) if measured else (),
            schema=(copy.deepcopy(AGGREGATE),) if schema else (),
        )

    def call_tool(self, name, arguments, *, measured=True, schema=True):
        specs = self.tool_specs(measured=measured, schema=schema)
        if name not in [spec.name for spec in (*specs.measured, *specs.schema)]:
            return ToolAnswer(f"No enabled tool is named {name}", True)
        if name in self._answers:
            return self._answers[name]
        received = json.loads(arguments) if isinstance(arguments, str) else dict(arguments)
        return ToolAnswer(json.dumps({"name": name, "arguments": received}), False)


def build_result(pointers, display_name, score, text, tokens, *, is_pruned=False, is_stub=False):
    return Match(
        pointers=pointers,
        display_name=display_name,
        score=score,
        text=text,
        tokens=tokens,
        value=None if is_stub else {"name": display_name},
        stubs=(),
        is_pruned=is_pruned,
        is_stub=is_stub,
    )


class ScriptedChatModel(BaseChatModel):
    """A chat model that gives its replies in turn and keeps, per request, the messages it received and the tools it was
    bound to, in the form a tool-calling API takes."""

    replies: list[AIMessage]
    received: list = Field(default_factory=list)
    offered: list = Field(default_factory=list)

    @property
    def _llm_type(self):
        return "scripted"

    def bind_tools(self, tools, *, tool_choice=None, **kwargs):
        return self.bind(tools=[convert_to_openai_tool(tool) for tool in tools], **kwargs)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        reply = self.replies[len(self.received)]
        self.received.append(list(messages))
        self.offered.append(kwargs.get("tools", []))
        return ChatResult(generations=[ChatGeneration(message=reply)])
