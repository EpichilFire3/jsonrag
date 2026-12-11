"""The spend-capped agent run: an agent with the product's tools answers a
sample of questions, one after another, until the questions or the money are gone.

`sample_questions` fixes the sample and its order before the run, in proportion to the templates and from a seed that the
report records. `run_agent` opens a toolbox for each question, counts the cost of every reply, starts no question once the spend has reached the limit,
and reports the score over the questions it finished, with their number. The model is injected: a stub answers at no
cost, and `connect` builds the pinned DeepSeek client from the key in the environment, which no line here prints or
writes.
"""

import os
import random
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple, Protocol

from pydantic import JsonValue

from jsonrag.contracts import Frozen
from jsonrag.tools import ToolAnswer, ToolSpecs
from jsonrag_eval.clients import ChatMessage, ClientFactory, ToolSpec
from jsonrag_eval.pinned import Completion, ResponseCache
from jsonrag_eval.routing import Workload
from jsonrag_eval.spend import CostLog, MissingCost, SpendCapReached

KEY_NAME = "OPENROUTER_API_KEY"
MODEL = "deepseek/deepseek-v4.1-flash"
TOOL_CALL_LIMIT = 15
LIMIT_MESSAGE = "No more tool calls will be answered. Your next reply must be your answer."
SYSTEM = (
    "You answer a question about documents with the tools you are given. Use the tools to find what the question "
    "asks, then reply with the answer alone."
)


class Question(Frozen):
    id: str
    template: str
    text: str


class Unbuildable(Exception):
    """The product cannot be built over the question's document; the question is scored wrong, at no cost."""


class AgentModel(Protocol):
    """What the loop needs of a model: a pinned ChatClient, or a stub."""

    def call(self, messages: Sequence[ChatMessage], tag: str = "", tools: Sequence[ToolSpec] = ()) -> Completion: ...


class Toolbox(Protocol):
    """What the loop needs of the product: a retriever."""

    def tool_specs(self, *, schema: bool) -> ToolSpecs: ...
    def call_tool(self, name: str, arguments: str | Mapping[str, JsonValue], *, schema: bool) -> ToolAnswer: ...


class AnswerRow(Frozen):
    """A finished question. `answer` is None when the model asked for tools after the limit message."""

    question: str
    template: str
    answer: str | None
    is_right: bool
    cost: float
    tool_calls: int


class AgentReport(Frozen):
    seed: int
    limit: float
    spent: float
    order: tuple[str, ...]
    rows: tuple[AnswerRow, ...]
    is_stopped: bool

    @property
    def score(self) -> float | None:
        return sum(row.is_right for row in self.rows) / len(self.rows) if self.rows else None


def sample_questions(questions: Sequence[Question], count: int, seed: int) -> tuple[Question, ...]:
    """`count` questions, each template with its share of them (the largest remainders take the leftover), chosen at
    random within the template and put in a random order, all from `seed`."""
    generator = random.Random(seed)
    by_template: defaultdict[str, list[Question]] = defaultdict(list)
    for question in questions:
        by_template[question.template].append(question)
    shares = {name: count * len(group) / len(questions) for name, group in sorted(by_template.items())}
    quota = {name: int(share) for name, share in shares.items()}
    by_remainder = sorted(shares, key=lambda name: (quota[name] - shares[name], name))
    for name in by_remainder[: count - sum(quota.values())]:
        quota[name] += 1
    chosen = [q for name, group in sorted(by_template.items()) for q in generator.sample(group, quota[name])]
    generator.shuffle(chosen)
    return tuple(chosen)


def connect(workload: Workload, cache_directory: Path, cost_log: Path, limit: float, model: str = MODEL) -> AgentModel:
    """The pinned model's client. The key is read from the environment and goes nowhere but the request header."""
    key = os.environ.get(KEY_NAME)
    if not key:
        raise OSError(f"the environment variable {KEY_NAME} is not set")
    factory = ClientFactory(workload, CostLog(cost_log, limit))
    return factory.pinned_llm(api_key=key, model=model, cache=ResponseCache(cache_directory), is_agent=True)


class _Conversation(NamedTuple):
    answer: str | None
    cost: float
    used: int
    spent: float
    is_stopped: bool


def _converse(model: AgentModel, toolbox: Toolbox, question: Question, spent: float, limit: float) -> _Conversation:
    """One question's exchange with the model until it answers, runs out of tool calls or the spend reaches the limit.
    `spent` is the run's spend before it, and comes back with this question's cost added reply by reply."""
    specs = toolbox.tool_specs(schema=True)  # all ten tools: P3's run stays replicable under the preset's seven
    tools = [
        ToolSpec(name=t.name, description=t.description, parameters=t.parameters)
        for t in (*specs.measured, *specs.schema)
    ]
    messages = [ChatMessage(role="system", content=SYSTEM), ChatMessage(role="user", content=question.text)]
    cost = 0.0
    used = 0
    answer: str | None = None
    is_over = False
    is_stopped = False
    while True:
        if spent >= limit:
            is_stopped = True
            break
        try:
            reply = model.call(messages, "", tools)
        except SpendCapReached:
            is_stopped = True
            break
        if reply.usage is None or reply.usage.cost is None:
            raise MissingCost(f"the reply to {question.id} carries no cost")
        cost += reply.usage.cost
        spent += reply.usage.cost
        if not reply.tool_calls:
            answer = reply.content
            break
        if is_over:
            break
        messages.append(ChatMessage(role="assistant", content=reply.content, tool_calls=reply.tool_calls))
        for call in reply.tool_calls:
            if used == TOOL_CALL_LIMIT:
                text = LIMIT_MESSAGE
            else:
                text = toolbox.call_tool(call.name, call.arguments, schema=True).text
                used += 1
            messages.append(ChatMessage(role="tool", content=text, tool_call_id=call.id))
        if used == TOOL_CALL_LIMIT and not is_over:
            messages.append(ChatMessage(role="user", content=LIMIT_MESSAGE))
        is_over = used == TOOL_CALL_LIMIT
    return _Conversation(answer, cost, used, spent, is_stopped)


def run_agent(
    model: AgentModel,
    open_toolbox: Callable[[Question], Toolbox],
    sample: Sequence[Question],
    grade: Callable[[Question, str], bool],
    *,
    seed: int,
    limit: float,
    on_row: Callable[[AnswerRow], None] = lambda row: None,
) -> AgentReport:
    """The questions in order. Every reply's usage.cost is added to the spend before the next call; a reply without
    one raises MissingCost, since a run that cannot count its spend must not go on. A question in flight when the spend
    reaches the limit is dropped, not scored. The last reply can overshoot the limit by its own cost."""
    spent = 0.0
    rows: list[AnswerRow] = []
    is_stopped = False
    for question in sample:
        if spent >= limit:
            is_stopped = True
            break
        try:
            toolbox = open_toolbox(question)
        except Unbuildable:
            row = AnswerRow(
                question=question.id, template=question.template, answer=None, is_right=False, cost=0.0, tool_calls=0
            )
            rows.append(row)
            on_row(row)
            continue
        talk = _converse(model, toolbox, question, spent, limit)
        spent = talk.spent
        if talk.is_stopped:
            is_stopped = True
            break
        row = AnswerRow(
            question=question.id,
            template=question.template,
            answer=talk.answer,
            is_right=talk.answer is not None and grade(question, talk.answer),
            cost=talk.cost,
            tool_calls=talk.used,
        )
        rows.append(row)
        on_row(row)
    return AgentReport(
        seed=seed, limit=limit, spent=spent, order=tuple(q.id for q in sample), rows=tuple(rows), is_stopped=is_stopped
    )
