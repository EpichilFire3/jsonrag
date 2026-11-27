"""What the P3 agent tests share (.epf3/spec/p3-agent-card.md, Behaviour 8 to 10, 17 and 18; Technical constraints: "the
tools over a fixture index, the agent loop with a scripted fake model").

The hand documents are built through the real OpenAPI adapter and indexed by the real OperationIndex over the
deterministic hash embedder and a file embedding cache in a temporary directory. The model boundary is the AgentModel
Protocol: ScriptedModel answers each call with the next scripted turn, a plan or a list of tool calls numbered call-1,
call-2, ... across the task, and records the messages and tools it received; a call past its script fails the test.
The spec card and the budgeted list are the plain strings CARD and build_list's, so the prompt shows whether a cell
injected them.

An operation's id is its JSON Pointer in the document, the form expand_ref takes too (ledger ruling 2).
"""

import json
from typing import NamedTuple

from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.pinned import Completion, ToolCall, Usage
from p1_retrieval.indexes import Embeddings
from p3_agent.agent_task import run_agent_task
from p3_agent.tools import OperationIndex

DEEPSEEK = "deepseek/deepseek-v4.1-flash"
PINNED_PROVIDER = "DeepInfra"
TASK = "task-kennel-001"
QUERY = "Open a new kennel for the Riverside shelter"
CARD = "CARD-MARKER Kennel Network API 1.0.0, 3 operations, tags kennels (2) and dogs (1)"
PLAN = '{"requests": [{"method": "POST", "path": "/kennel-openings", "params": {}, "body": {"name": "Riverside"}}]}'
SENT_AT = "2026-11-27T18:30:00+00:00"
TURN_USAGE = Usage(prompt_tokens=12, output_tokens=3, reasoning_tokens=None, cost=0.25)

EXPLICIT_TOOL_NAMES = ["expand_ref", "find_operations", "get_operation", "search_text"]

# Words that appear in one place of the kennels document only.
COMPONENT_WORD = "Brightwater"
OPERATION_WORD = "microchip"

LIST_KENNELS_ID = "/paths/~1kennels/get"
OPEN_KENNEL_ID = "/paths/~1kennel-openings/post"
DOG_ID = "/paths/~1dogs~1{dogId}/get"
KENNEL_POINTER = "/components/schemas/Kennel"
UNKNOWN_ID = "/paths/~1nowhere/get"
MISSING_POINTER = "/components/schemas/Nowhere"

KENNEL = {
    "description": "A kennel holds up to four dogs; its warden reports to Brightwater",
    "properties": {"name": {"type": "string"}},
    "type": "object",
}

KENNELS = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Network API", "version": "1.0.0"},
    "paths": {
        "/kennels": {
            "get": {
                "operationId": "listKennels",
                "summary": "List every kennel",
                "tags": ["kennels"],
                "responses": {
                    "200": {
                        "description": "The kennels",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Kennel"}}},
                    }
                },
            }
        },
        "/kennel-openings": {
            "post": {
                "operationId": "openKennel",
                "summary": "Open a kennel",
                "tags": ["kennels"],
                "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Kennel"}}}},
                "responses": {"201": {"description": "Opened"}},
            }
        },
        "/dogs/{dogId}": {
            "get": {
                "operationId": "getDog",
                "summary": "Fetch one dog",
                "description": "Returns a dog by its microchip number.",
                "tags": ["dogs"],
                "parameters": [{"name": "dogId", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "The dog"}},
            }
        },
    },
    "components": {"schemas": {"Kennel": KENNEL}},
}
KENNELS_NAME = "kennels.json"
KENNELS_SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90"

# Eleven operations that all match "grooming room": one more than a tool lists.
ROOMS = {
    "openapi": "3.0.3",
    "info": {"title": "Grooming Rooms API", "version": "1.0.0"},
    "paths": {
        f"/rooms/r{number}": {
            "get": {
                "operationId": f"bookRoom{number}",
                "summary": "Book a grooming room",
                "responses": {"200": {"description": "Booked"}},
            }
        }
        for number in range(11)
    },
}
ROOMS_NAME = "rooms.json"
ROOMS_SHA = "0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f0"

# The kennels document with an unreferenced component of 30,000 o200k_base tokens of text ("hello" is one token, each
# further " hello" one more), so the whole specification is over 30,000 tokens.
ARCHIVE = {
    **KENNELS,
    "components": {
        "schemas": {
            "Kennel": KENNEL,
            "Archive": {"description": " ".join(["hello"] * 30000), "type": "string"},
        }
    },
}
ARCHIVE_NAME = "archive.json"
ARCHIVE_SHA = "5e4d3c2b1a0f9e8d7c6b5a4938271605e4d3c2b1a0f9e8d7c6b5a49382716054"


def build_index(document, name, sha, cache_root, embedder):
    """The OperationIndex of a copy of document, its vectors from embedder through a file cache at cache_root."""
    graph = OpenApiAdapter().build(json.loads(json.dumps(document)), name, sha)
    return OperationIndex(graph, Embeddings(embedder, FileEmbeddingCache(cache_root)))


def build_list(query):
    """The stand-in budgeted list for a query: a marker naming the query."""
    return f"LIST-MARKER for {query}"


class Received(NamedTuple):
    """One call the scripted model received."""

    messages: tuple
    tools: tuple


def completion(content, tool_calls):
    """A whole reply from the pinned endpoint: every field a Completion holds."""
    return Completion(
        content=content,
        model=DEEPSEEK,
        provider=PINNED_PROVIDER,
        usage=TURN_USAGE,
        tool_calls=tool_calls,
        finish_reason="tool_calls" if tool_calls else "stop",
        sent_at=SENT_AT,
        duration_seconds=0.5,
        attempts=1,
        from_cache=False,
    )


class ScriptedModel:
    """An AgentModel answering each call with the next turn: a plan (a string) or a list of (tool name, arguments
    text) calls. A call past the script fails the test."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.received = []
        self.next_call = 1

    def call(self, messages, tag="", tools=()):
        self.received.append(Received(tuple(messages), tuple(tools)))
        if len(self.received) > len(self.turns):
            raise AssertionError(f"model call {len(self.received)} is past the {len(self.turns)} scripted turns")
        turn = self.turns[len(self.received) - 1]
        if isinstance(turn, str):
            return completion(turn, ())
        calls = []
        for name, arguments in turn:
            calls.append(ToolCall(id=f"call-{self.next_call}", name=name, arguments=arguments))
            self.next_call += 1
        return completion("", tuple(calls))


FIND_ARGUMENTS = '{"query": "kennel"}'


def find_calls(count):
    """One turn of count find_operations calls."""
    return [("find_operations", FIND_ARGUMENTS)] * count


def run_task(model, cell, index):
    """The row of the kennel task run by model in cell over index."""
    return run_agent_task(model, DEEPSEEK, cell, TASK, QUERY, index=index, card=CARD, build_list=build_list)


def prompt_text(messages):
    """Every message's content, one after another."""
    return "\n".join(message.content for message in messages)


def tool_contents(messages, call_id):
    """The content of each tool message answering call_id."""
    return [message.content for message in messages if message.role == "tool" and message.tool_call_id == call_id]


def contents_from(messages, call_id):
    """The content of the tool message answering call_id and of every message after it."""
    positions = [
        position
        for position, message in enumerate(messages)
        if message.role == "tool" and message.tool_call_id == call_id
    ]
    return [message.content for message in messages[positions[0] :]]


def build_tool_call_body(calls, *, cost, provider=PINNED_PROVIDER, model=DEEPSEEK):
    """A whole OpenRouter chat completion whose message asks for calls, given as (id, name, arguments text)."""
    payload = {
        "id": "gen-1764268200-stub",
        "provider": provider,
        "model": model,
        "object": "chat.completion",
        "created": 1764268200,
        "choices": [
            {
                "index": 0,
                "finish_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}
                        for call_id, name, arguments in calls
                    ],
                },
            }
        ],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15, "cost": cost},
    }
    return json.dumps(payload)
