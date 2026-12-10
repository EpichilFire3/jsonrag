"""The LangChain integration: the tools of a built retriever, a LangChain retriever over it and the middleware that
turns it into an agent.

It reaches a retriever only through `retrieve`, `tool_specs`, `call_tool` and `card`, and names no tool, argument or unit
type: the retriever's own specs decide what the model is offered. Install it with the extra `jsonrag[langchain]`.
"""

import asyncio
import json
import logging
import threading
import weakref
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, Literal, NotRequired, Protocol

from langchain.agents.middleware import (
    AgentMiddleware,
    AgentState,
    ModelRequest,
    ModelResponse,
    Runtime,
    ToolCallRequest,
)
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.retrievers import BaseRetriever
from langchain_core.tools import StructuredTool, ToolException
from langgraph.types import Command
from pydantic import JsonValue, SkipValidation

from jsonrag.context import Context
from jsonrag.repair import FENCE, Reading, read_reply
from jsonrag.tokens import count_tokens
from jsonrag.tools import ToolAnswer, ToolSpecs

logger = logging.getLogger(__name__)

HINT = "A summary of the document and the parts most likely to matter for the task are given with the task."
TOOLS_HINT = " You have tools to look up other parts."
LIMIT_MESSAGE = "No more tool calls will be answered. Reply with your answer now."
UNREAD: tuple[Reading, ...] = ("unparseable", "prose only", "no reply")
# The Contexts a middleware keeps for the turns in progress. A turn's entry is dropped when its run ends; the bound, with
# the least recently used going first, only guards a server against runs that never end.
KEPT_TURNS = 128

_LOCKS: weakref.WeakKeyDictionary[Any, threading.Lock] = weakref.WeakKeyDictionary()
_LOCKS_GUARD = threading.Lock()


class BuiltRetriever(Protocol):
    """What the integration asks of a retriever."""

    @property
    def card(self) -> str: ...

    def retrieve(self, query: str, budget: int | None = None, *, types: Sequence[str] | None = None) -> Context: ...

    def tool_specs(self, *, measured: bool = True, schema: bool = False) -> ToolSpecs: ...

    def call_tool(
        self, name: str, arguments: str | Mapping[str, JsonValue], *, measured: bool = True, schema: bool = False
    ) -> ToolAnswer: ...


class _ModelArgumentsTool(StructuredTool):
    """A tool whose call hands the model's arguments to `func` as one mapping. LangChain's own tools spread them into
    the keyword arguments of `_run`, where a model's key named `config`, `run_manager` or `self` meets the parameter
    LangChain fills in itself and either replaces the value or fails the call."""

    def _to_args_and_kwargs(
        self, tool_input: str | dict[str, Any], tool_call_id: str | None
    ) -> tuple[tuple[Any, ...], dict[str, Any]]:
        _, arguments = super()._to_args_and_kwargs(tool_input, tool_call_id)
        return (arguments,), {}


def get_retriever_lock(retriever: BuiltRetriever) -> threading.Lock:
    """The one lock of the retriever, held around each of the integration's calls of `retrieve` and `call_tool`: the
    agent framework runs the parallel tool calls of one turn on threads and a retriever is not stated safe under
    concurrent calls."""
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(retriever, threading.Lock())


def retriever_tools(retriever: BuiltRetriever, *, schema: bool = False) -> list[StructuredTool]:
    """One tool for each spec `tool_specs` gives: the preset's seven (the measured four, and search, aggregate and
    list_values of the schema set), and all six of the schema set beside the measured four when `schema` is on. Each carries its
    spec's name, description and JSON Schema as given. LangChain does not validate a call's arguments (a dict schema is
    never checked), so they reach `call_tool` as the model sent them and the retriever words every refusal of a tool
    that exists (for a name no tool has, LangChain's tool node answers before any tool runs). An error answer is raised
    as a handled `ToolException`, which LangChain turns into a tool message with status error."""
    specs = retriever.tool_specs(measured=True, schema=schema)

    def make(name: str, description: str, parameters: dict[str, JsonValue]) -> StructuredTool:
        def call(arguments: dict[str, JsonValue]) -> str:
            with get_retriever_lock(retriever):
                answer = retriever.call_tool(name, arguments, measured=True, schema=schema)
            if answer.is_error:
                raise ToolException(answer.text)
            return answer.text

        return _ModelArgumentsTool(
            name=name, description=description, args_schema=parameters, func=call, handle_tool_error=True
        )

    return [make(spec.name, spec.description, spec.parameters) for spec in (*specs.measured, *specs.schema)]


class DocumentRetriever(BaseRetriever):
    """A LangChain retriever over a built retriever: a query returns one Document per result of its Context, in rank
    order, with the result's text and its pointers, display name, score, token count and stub, pruned and whole-document
    flags as metadata. A document small enough to fit beside its card has no results: its Context is the card and the
    whole document, and the Document is the whole document (one for each document of a set), flagged. The document card
    is not a Document; it is `card`. It always retrieves, with `budget` when one is given."""

    retriever: SkipValidation[BuiltRetriever]
    budget: int | None = None

    def __init__(self, retriever: BuiltRetriever, budget: int | None = None) -> None:
        super().__init__(retriever=retriever, budget=budget)

    @property
    def card(self) -> str:
        return self.retriever.card

    def _get_relevant_documents(self, query: str) -> list[Document]:
        with get_retriever_lock(self.retriever):
            context = self.retriever.retrieve(query, self.budget)
        return [
            Document(
                page_content=match.text,
                metadata={
                    "pointers": list(match.pointers),
                    "display_name": match.display_name,
                    "score": match.score,
                    "tokens": match.tokens,
                    "is_stub": match.is_stub,
                    "is_pruned": match.is_pruned,
                    "is_whole_document": bool(context.whole),
                },
            )
            for match in context.results or context.whole
        ]


class RetrieverState(AgentState[Any]):
    """The two entries the middleware adds to the returned state when it is given a reply key."""

    jsonrag_reply: NotRequired[dict[str, JsonValue] | None]
    jsonrag_reading: NotRequired[Reading]


def _is_text(block: str | dict[str, Any]) -> bool:
    return isinstance(block, str) or block.get("type") == "text"


def _read_text(message: AnyMessage) -> str:
    """The message's text: its content, or its text blocks joined by one newline."""
    if isinstance(message.content, str):
        return message.content
    return "\n".join(block if isinstance(block, str) else block["text"] for block in message.content if _is_text(block))


def _find_human_index(messages: Sequence[AnyMessage]) -> int:
    """The position of the latest human message, -1 when there is none."""
    return next((i for i in range(len(messages) - 1, -1, -1) if isinstance(messages[i], HumanMessage)), -1)


def _list_turn_answers(messages: Sequence[AnyMessage], names: frozenset[str]) -> list[ToolMessage]:
    """The answers of the named tools since the latest human message."""
    since = messages[_find_human_index(messages) + 1 :]
    return [message for message in since if isinstance(message, ToolMessage) and message.name in names]


def _make_turn_key(message: AnyMessage) -> tuple[str | None, str]:
    """What identifies a turn's kept Context: the latest human message's id and text."""
    return message.id, _read_text(message)


class RetrieverMiddleware(AgentMiddleware[RetrieverState, None, Any]):
    """Makes an agent of a built retriever: pass it as middleware to LangChain's `create_agent`.

    For every model call it replaces the latest human message, for that call only, with the Context of that message's
    text, a blank line, `Task: ` and the text, and appends a hint to the system prompt; the stored messages keep the bare
    message. The hybrid preset gives the agent the tools of `retriever_tools` (the preset's seven, and the whole schema set when `schema` is on),
    which answer at most `tool_call_limit` calls per user turn; the implicit preset gives it none. `gate` is a callable
    from the messages to yes or no, asked once per human message; on no the document card stands in the Context's place.
    With a `reply_key` the final reply is read with the repair parser and the state gets `jsonrag_reply` and
    `jsonrag_reading`. `budget` and `types` (primary unit types) go to `retrieve`, `types` only when given."""

    state_schema = RetrieverState

    def __init__(
        self,
        retriever: BuiltRetriever,
        *,
        preset: Literal["hybrid", "implicit"] = "hybrid",
        schema: bool = False,
        tool_call_limit: int = 15,
        reply_key: str | None = None,
        budget: int | None = None,
        types: Sequence[str] | None = None,
        gate: Callable[[Sequence[AnyMessage]], bool] = lambda messages: True,
    ) -> None:
        if preset not in ("hybrid", "implicit"):
            raise ValueError(f"The preset is hybrid or implicit, not {preset!r}")
        if preset == "implicit" and schema:
            raise ValueError("The implicit preset has no tools, so the schema set cannot be switched on")
        self.retriever = retriever
        self.preset = preset
        self.tool_call_limit = tool_call_limit
        self.reply_key = reply_key
        self.budget = budget
        self.types = types
        self.gate = gate
        self.tools = retriever_tools(retriever, schema=schema) if preset == "hybrid" else []
        self._names = frozenset(tool.name for tool in self.tools)
        self._contexts: OrderedDict[tuple[str | None, str], str] = OrderedDict()
        self._contexts_lock = threading.Lock()

    def read_query(self, messages: Sequence[AnyMessage], message: HumanMessage) -> str:
        """What is searched for a human message, given the conversation's messages (the sequence the gate gets): the
        message's text. Override it to rewrite a follow-up from the turns before it; the message sent to the model still
        carries its own text after `Task: `."""
        return _read_text(message)

    def _fetch_context_text(self, messages: Sequence[AnyMessage], message: HumanMessage) -> str:
        """The Context (or, when the gate says no, the document card) of the message, asked and retrieved once per
        message: later model calls of the turn reuse it. Blocks, so a caller runs it in a thread under `ainvoke`."""
        key = _make_turn_key(message)
        with self._contexts_lock:
            if key in self._contexts:
                self._contexts.move_to_end(key)
                return self._contexts[key]
        try:
            is_wanted = bool(self.gate(messages))
        except Exception:
            logger.warning("The retrieval gate raised, so the message is retrieved for", exc_info=True)
            is_wanted = True
        if is_wanted:
            extra = {} if self.types is None else {"types": self.types}
            query = self.read_query(messages, message)
            with get_retriever_lock(self.retriever):
                context = self.retriever.retrieve(query, self.budget, **extra)
            text, tokens = context.text, context.tokens
        else:
            text = self.retriever.card
            tokens = count_tokens(text)
        logger.debug("The retrieval gate answered %s; the Context is %d tokens", is_wanted, tokens)
        if message.id is not None:
            with self._contexts_lock:
                self._contexts[key] = text
                if len(self._contexts) > KEPT_TURNS:
                    self._contexts.popitem(last=False)
        return text

    def _withdraw_tools(self, request: ModelRequest[None]) -> ModelRequest[None]:
        """The request, without the retriever's tools once one call of the turn was answered with the limit sentence."""
        if not any(answer.content == LIMIT_MESSAGE for answer in _list_turn_answers(request.messages, self._names)):
            return request
        return request.override(
            tools=[tool for tool in request.tools if getattr(tool, "name", None) not in self._names]
        )

    def _place_context(self, request: ModelRequest[None], index: int, context: str) -> ModelRequest[None]:
        message = request.messages[index]
        task = f"{context}\n\nTask: {_read_text(message)}"
        content = (
            task
            if isinstance(message.content, str)
            else [
                {"type": "text", "text": task},
                *(block for block in message.content if not _is_text(block)),
            ]
        )
        messages = list(request.messages)
        messages[index] = message.model_copy(update={"content": content})
        hint = HINT + (TOOLS_HINT if self.preset == "hybrid" else "")
        system = request.system_message
        if system is None:
            system = SystemMessage(content=hint)
        elif isinstance(system.content, str):
            system = SystemMessage(content=f"{system.content} {hint}")
        else:
            system = system.model_copy(update={"content": [*system.content, {"type": "text", "text": f" {hint}"}]})
        return request.override(messages=messages, system_message=system)

    def _find_queryable_index(self, request: ModelRequest[None]) -> int:
        """The position of the latest human message when it holds text, else -1: a request without one, or whose
        latest holds none (an image alone), goes on as it is, with no gate and no retrieval."""
        index = _find_human_index(request.messages)
        return index if index >= 0 and _read_text(request.messages[index]).strip() else -1

    def wrap_model_call(
        self, request: ModelRequest[None], handler: Callable[[ModelRequest[None]], ModelResponse[Any]]
    ) -> ModelResponse[Any] | AIMessage:
        request = self._withdraw_tools(request)
        if (index := self._find_queryable_index(request)) >= 0:
            context = self._fetch_context_text(request.messages, request.messages[index])
            request = self._place_context(request, index, context)
        return handler(request)

    async def awrap_model_call(
        self, request: ModelRequest[None], handler: Callable[[ModelRequest[None]], Awaitable[ModelResponse[Any]]]
    ) -> ModelResponse[Any] | AIMessage:
        request = self._withdraw_tools(request)
        if (index := self._find_queryable_index(request)) >= 0:
            context = await asyncio.to_thread(self._fetch_context_text, request.messages, request.messages[index])
            request = self._place_context(request, index, context)
        return await handler(request)

    def _answer_over_limit(self, request: ToolCallRequest) -> ToolMessage | None:
        """The limit sentence as the answer of a call of the retriever's tools past the limit: the answers since the
        latest human message, plus the calls of the retriever's tools earlier in the same reply, as P3 counted them."""
        call = request.tool_call
        if call["name"] not in self._names:
            return None
        messages = request.state["messages"]
        reply = next(message for message in reversed(messages) if isinstance(message, AIMessage))
        position = [other["id"] for other in reply.tool_calls].index(call["id"])
        earlier = sum(other["name"] in self._names for other in reply.tool_calls[:position])
        if len(_list_turn_answers(messages, self._names)) + earlier < self.tool_call_limit:
            return None
        return ToolMessage(content=LIMIT_MESSAGE, name=call["name"], tool_call_id=call["id"])

    def wrap_tool_call(
        self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]]
    ) -> ToolMessage | Command[Any]:
        return self._answer_over_limit(request) or handler(request)

    async def awrap_tool_call(
        self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]]
    ) -> ToolMessage | Command[Any]:
        return self._answer_over_limit(request) or await handler(request)

    def after_agent(self, state: RetrieverState, runtime: Runtime[None]) -> dict[str, Any] | None:
        """Drops the turn's kept Context, as the run is over. With a reply key, adds both entries of every turn:
        `jsonrag_reply` is None when the final reply gave no object, so a checkpointed conversation never keeps an earlier
        turn's object beside this turn's label."""
        if (index := _find_human_index(state["messages"])) >= 0:
            with self._contexts_lock:
                self._contexts.pop(_make_turn_key(state["messages"][index]), None)
        if self.reply_key is None:
            return None
        last = state["messages"][-1] if state["messages"] else None
        reply = last.text or None if isinstance(last, AIMessage) else None
        text, reading = read_reply(reply, self.reply_key)
        if reading in UNREAD:
            return {"jsonrag_reply": None, "jsonrag_reading": reading}
        # "as sent" returns the reply with its fence, which the parser only stripped to test it.
        fenced = FENCE.match(text.strip())
        return {"jsonrag_reply": json.loads(fenced.group(1) if fenced else text), "jsonrag_reading": reading}

    async def aafter_agent(self, state: RetrieverState, runtime: Runtime[None]) -> dict[str, Any] | None:
        return self.after_agent(state, runtime)
