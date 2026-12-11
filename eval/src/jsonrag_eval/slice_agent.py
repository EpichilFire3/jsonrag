"""The tool-call loop of the end-to-end slice and the jq agent's three read-only tools.

The loop is a copy of the earlier agent experiment's own (p3_agent.agent_task.run_agent_task), which this package cannot
import: that package depends on this one. It differs in what the slice needs: any toolbox, a window check before every
call (spec Failure 32), and no list or plan. One call of the loop with no toolbox is a context arm's whole exchange.
"""

import json
import re
import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, JsonValue, ValidationError

from jsonrag.contracts import Frozen
from jsonrag.remote import ProviderError
from jsonrag.retriever import Retriever
from jsonrag.stage_limits import RunPaused
from jsonrag.tokens import count_tokens, cut_tokens
from jsonrag.tools import ToolAnswer
from jsonrag_eval.agent_run import AgentModel
from jsonrag_eval.clients import ChatMessage, ToolSpec
from jsonrag_eval.pinned import AGENT_SETTINGS, Completion, ToolCall, ToolCallRejected
from jsonrag_eval.spend import MissingCost

WINDOW_TOKENS = 131_072
# The most a reply can bill in tokens, which the window check keeps room for.
_max_tokens = AGENT_SETTINGS["max_tokens"]
assert isinstance(_max_tokens, int)
REPLY_ROOM = _max_tokens
TOOL_CALL_LIMIT = 15
CUT_TOKENS = 4_000
JQ_SECONDS = 20
LIMIT_MESSAGE = (
    "No more tool calls will be answered. Your next reply must be your answer, as the JSON object asked for."
)
OVERFLOW_WORDS = ("context length", "context_length", "maximum context", "too many tokens")
Outcome = Literal["replied", "ran out of window", "does not fit the window"]


class Toolbox(Protocol):
    specs: tuple[ToolSpec, ...]

    def call(self, name: str, arguments: str) -> ToolAnswer: ...


class CallRecord(Frozen):
    name: str
    arguments: str
    is_error: bool
    tokens: int


class Exchange(Frozen):
    """One question's exchange with a model. `reply` is None when no reply came: a window outcome, or a last turn that asked
    for tools again."""

    reply: str | None
    outcome: Outcome
    calls: tuple[CallRecord, ...]
    refused_calls: int
    llm_calls: int
    prompt_tokens: int
    output_tokens: int
    cost: float
    providers: tuple[str, ...]


class Jsonrag:
    """The product's own measured tools of a built retriever, its answers uncut: the arm measures what users get."""

    def __init__(self, retriever: Retriever) -> None:
        self._retriever = retriever
        self.specs = tuple(
            ToolSpec(name=tool.name, description=tool.description, parameters=tool.parameters)
            for tool in retriever.tool_specs(measured=True, schema=False).measured
        )

    def call(self, name: str, arguments: str) -> ToolAnswer:
        return self._retriever.call_tool(name, arguments, measured=True, schema=False)


class _Expression(BaseModel):
    expression: str


class _Pattern(BaseModel):
    pattern: str


class _Range(BaseModel):
    start: int
    end: int


def cut_output(text: str) -> str:
    """The text cut at 4,000 tokens, the cut marked in the text the agent sees."""
    cut = cut_tokens(text, CUT_TOKENS)
    return (
        text if cut == text else f"{cut}\n[output cut at {CUT_TOKENS:,} tokens; it was {count_tokens(text):,} tokens]"
    )


class JqAgent:
    """jq, grep and a line range over one pretty-printed copy of the document, however the file was written: a minified
    file is one line, so grep on it would return the whole document. The copy is written read-only, no tool takes a path or
    writes, and jq runs with an empty environment so that no expression reads a key out of it."""

    def __init__(self, document: JsonValue, directory: Path) -> None:
        self.path = directory / "document.json"
        text = json.dumps(document, indent=2, ensure_ascii=False)
        self.path.write_text(text, encoding="utf-8")
        self.path.chmod(0o444)
        self._lines = text.splitlines()
        self.specs = (
            ToolSpec(
                name="jq",
                description="Run a jq expression over the document.",
                parameters=_Expression.model_json_schema(),
            ),
            ToolSpec(
                name="grep",
                description="Lines of the pretty-printed document matching a regular expression, with line numbers.",
                parameters=_Pattern.model_json_schema(),
            ),
            ToolSpec(
                name="read_lines",
                description="Lines start to end (1-based, inclusive) of the pretty-printed document.",
                parameters=_Range.model_json_schema(),
            ),
        )

    def call(self, name: str, arguments: str) -> ToolAnswer:
        try:
            if name == "jq":
                return self._jq(_Expression.model_validate_json(arguments).expression)
            if name == "grep":
                return self._grep(_Pattern.model_validate_json(arguments).pattern)
            if name == "read_lines":
                found = _Range.model_validate_json(arguments)
                return self._read(found.start, found.end)
        except ValidationError as invalid:
            return ToolAnswer(f"Error: the arguments of {name} are not valid: {invalid.errors()[0]['msg']}", True)
        return ToolAnswer(f"Error: there is no tool {name}", True)

    def _jq(self, expression: str) -> ToolAnswer:
        jq = shutil.which("jq")
        if jq is None:
            raise FileNotFoundError("jq is not on the path")
        # A leading space keeps an expression that starts with "-" from being read as an option.
        try:
            done = subprocess.run(
                [jq, f" {expression}", str(self.path)],
                capture_output=True,
                text=True,
                timeout=JQ_SECONDS,
                env={},
                cwd=self.path.parent,
                check=False,
            )
        except (subprocess.TimeoutExpired, ValueError) as failed:
            return ToolAnswer(f"Error: jq did not finish: {type(failed).__name__}", True)
        if done.returncode != 0:
            return ToolAnswer(cut_output(f"Error: {done.stderr.strip()}"), True)
        return ToolAnswer(cut_output(done.stdout), False)

    def _grep(self, pattern: str) -> ToolAnswer:
        try:
            found = re.compile(pattern)
        except re.error as invalid:
            return ToolAnswer(f"Error: the pattern is not a regular expression: {invalid}", True)
        hits = [f"{number}: {line}" for number, line in enumerate(self._lines, 1) if found.search(line)]
        return ToolAnswer(cut_output("\n".join(hits) or "no line matches"), False)

    def _read(self, start: int, end: int) -> ToolAnswer:
        if start < 1 or end < start or start > len(self._lines):
            return ToolAnswer(
                f"Error: lines {start} to {end} are out of bounds: the document has {len(self._lines)} lines", True
            )
        return ToolAnswer(cut_output("\n".join(self._lines[start - 1 : end])), False)


def history_form(call: ToolCall) -> ToolCall:
    """The call as the conversation carries it back: arguments that do not parse go back wrapped, because a provider may
    refuse a history holding them (P3, Addendum 10)."""
    try:
        json.loads(call.arguments)
    except ValueError:
        return call.model_copy(update={"arguments": json.dumps({"unparsable_arguments": call.arguments})})
    return call


def message_tokens(message: ChatMessage) -> int:
    calls = "".join(call.name + call.arguments for call in message.tool_calls or ())
    return count_tokens(message.content + calls) + 4


def _call_again_once(
    model: AgentModel,
    messages: list[ChatMessage],
    tools: Sequence[ToolSpec],
    before_call: Callable[[int], None],
    used: int,
) -> Completion:
    """The model's reply; when the provider refuses it for a tool call that does not parse (gpt-oss-20b does, in every
    column), the turn is sent once more, under the spend check again, and a second refusal is raised."""
    try:
        return model.call(messages, "", tools)
    except ToolCallRejected:
        before_call(used)
        return model.call(messages, "", tools)


def converse(
    model: AgentModel,
    messages: list[ChatMessage],
    toolbox: Toolbox | None,
    *,
    window: int = WINDOW_TOKENS,
    before_call: Callable[[int], None] = lambda tokens: None,
) -> Exchange:
    """Calls the model until it replies without tools, or its 15 tool calls are used and the last turn is over, or its next
    call would overflow the window (reply room included): "does not fit the window" when that is its first call, "ran out
    of window" after tool calls. `before_call` gets the prompt's tokens before every call and may raise to pause. Every
    call on the last turn is refused; the request keeps the tool specs, as the experiment's proven loop sent it."""
    tools = toolbox.specs if toolbox else ()
    used = sum(message_tokens(m) for m in messages) + count_tokens(json.dumps([t.to_wire() for t in tools]))
    calls: list[CallRecord] = []
    refused = prompt_tokens = output_tokens = llm_calls = 0
    cost = 0.0
    providers: set[str] = set()
    reply: str | None = None
    is_last_turn = False

    def finish(outcome: Outcome) -> Exchange:
        return Exchange(
            reply=reply,
            outcome=outcome,
            calls=tuple(calls),
            refused_calls=refused,
            llm_calls=llm_calls,
            prompt_tokens=prompt_tokens if llm_calls else used,
            output_tokens=output_tokens,
            cost=cost,
            providers=tuple(sorted(providers)),
        )

    while True:
        if used + REPLY_ROOM > window:
            return finish("ran out of window" if llm_calls else "does not fit the window")
        before_call(used)
        try:
            completion = _call_again_once(model, messages, tools, before_call, used)
        except ToolCallRejected:
            return finish("replied")  # the model's tool call did not parse twice: no reply
        except ProviderError as refusal:
            if any(words in refusal.body.lower() for words in OVERFLOW_WORDS):
                return finish("ran out of window" if llm_calls else "does not fit the window")
            # Not an overflow, and not already paused by the client's own retries (a refusal, another status it does not retry):
            # the run pauses with every row kept, as it does when the retries are spent (Addendum 1, clarification 10).
            raise RunPaused("provider", "the slice's model call", str(refusal)) from refusal
        llm_calls += 1
        providers.add(completion.provider or "")
        if completion.usage is None or completion.usage.cost is None:
            raise MissingCost("a reply of the slice carries no usage.cost")
        prompt_tokens += completion.usage.prompt_tokens or 0
        output_tokens += completion.usage.output_tokens or 0
        cost += completion.usage.cost
        if not completion.tool_calls:
            reply = completion.content
            return finish("replied")
        if is_last_turn or toolbox is None:
            return finish("replied")
        assistant = ChatMessage(
            role="assistant",
            content=completion.content,
            tool_calls=tuple(history_form(c) for c in completion.tool_calls),
        )
        messages.append(assistant)
        used += message_tokens(assistant)
        for call in completion.tool_calls:
            if len(calls) == TOOL_CALL_LIMIT:
                refused += 1
                text = LIMIT_MESSAGE
            else:
                answer = toolbox.call(call.name, call.arguments)
                text = answer.text
                calls.append(
                    CallRecord(
                        name=call.name, arguments=call.arguments, is_error=answer.is_error, tokens=count_tokens(text)
                    )
                )
            tool_message = ChatMessage(role="tool", content=text, tool_call_id=call.id)
            messages.append(tool_message)
            used += message_tokens(tool_message)
        if len(calls) == TOOL_CALL_LIMIT:
            is_last_turn = True
            if not refused:
                limit = ChatMessage(role="user", content=LIMIT_MESSAGE)
                messages.append(limit)
                used += message_tokens(limit)
