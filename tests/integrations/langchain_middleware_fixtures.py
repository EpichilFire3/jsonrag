"""Shared by the tests of the LangChain middleware: a stand-in retriever that answers any query and notes what it was
asked, and an agent built over it and run both ways.
"""

import asyncio
import os
import sys
import threading

import pytest
from langchain.agents import create_agent
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langchain_fixtures import CARD, StandInRetriever

from jsonrag.context import Context
from jsonrag.integrations.langchain import RetrieverMiddleware
from jsonrag.tools import ToolAnswer


class ReefRetriever(StandInRetriever):
    """The stand-in with a Context of 731 tokens for any query, which names the query, and a fixed answer per tool.

    `asked` has the query, the budget and the other arguments of each `retrieve`, `called` the tool name of each
    `call_tool`, and `threads` the thread of each of either."""

    def __init__(self, answers=None):
        super().__init__(
            answers=answers
            or {"find_unit": ToolAnswer("Coral garden", False), "aggregate": ToolAnswer("lagoon: 3", False)}
        )
        self.asked = []
        self.called = []
        self.threads = []

    def retrieve(self, query, budget=None, **given):
        self.threads.append(threading.current_thread())
        self.asked.append((query, budget, {name: list(value) for name, value in given.items()}))
        return Context(text=f"{CARD}\n\nReefs for: {query}", tokens=731, results=())

    def call_tool(self, name, arguments, *, measured=True, schema=True):
        self.threads.append(threading.current_thread())
        self.called.append(name)
        return super().call_tool(name, arguments, measured=measured, schema=schema)


class CrowdedRetriever(ReefRetriever):
    """Each call stays inside until a second one comes, for at most a fifth of a second; `overlapped` is set when one
    came."""

    def __init__(self):
        super().__init__()
        self.overlapped = threading.Event()
        self._inside = threading.Lock()

    def _stay(self):
        if not self._inside.acquire(blocking=False):
            self.overlapped.set()
            return
        self.overlapped.wait(0.2)
        self._inside.release()

    def retrieve(self, query, budget=None, **given):
        self._stay()
        return super().retrieve(query, budget, **given)

    def call_tool(self, name, arguments, *, measured=True, schema=True):
        self._stay()
        return super().call_tool(name, arguments, measured=measured, schema=schema)


@tool
def log_dive(query: str) -> str:
    """Write a dive in the caller's own log."""
    return f"Logged {query}"


def build_agent(
    model,
    retriever,
    *,
    tools=(),
    system_prompt=None,
    checkpointer=None,
    middleware_class=RetrieverMiddleware,
    **options,
):
    """An agent over the retriever; `options` are the middleware's."""
    return create_agent(
        model,
        list(tools),
        system_prompt=system_prompt,
        middleware=[middleware_class(retriever, **options)],
        checkpointer=checkpointer,
    )


def run_sync(agent, messages, config=None):
    return agent.invoke({"messages": messages}, config)


def run_async(agent, messages, config=None):
    return asyncio.run(agent.ainvoke({"messages": messages}, config))


run_both_ways = pytest.mark.parametrize(
    "run", [pytest.param(run_sync, id="sync"), pytest.param(run_async, id="async")]
)


def request_calls(*calls):
    """A model reply that asks for tool calls, each given as (call id, tool name)."""
    tool_calls = [{"name": name, "args": {"query": call_id}, "id": call_id} for call_id, name in calls]
    return AIMessage("", tool_calls=tool_calls)


def list_offered_names(model):
    """The names of the tools offered in each model call, sorted."""
    return [sorted(entry["function"]["name"] for entry in offered) for offered in model.offered]


def record_environment_readers(monkeypatch):
    """Record every read of os.environ by key, as (top-level package of the module that asked, key).

    The frames of the os and collections.abc mapping machinery are skipped, so the reader is the code that used it.
    """
    read = type(os.environ).__getitem__
    readers = []

    def note_reader(environment, key):
        frame = sys._getframe(1)
        while frame.f_globals.get("__name__") in {"os", "collections.abc", "_collections_abc"}:
            frame = frame.f_back
        readers.append((frame.f_globals.get("__name__", "").split(".")[0], key))
        return read(environment, key)

    monkeypatch.setattr(type(os.environ), "__getitem__", note_reader)
    return readers


def map_tool_answers(state):
    """The text of each tool message of the state, by its call id."""
    return {message.tool_call_id: message.content for message in state["messages"] if message.type == "tool"}
