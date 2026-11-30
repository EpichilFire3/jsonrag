"""Running one agent task (P3-agent spec, requirements 17 and 18, failures 52, 54 and 56): the model is called until it
returns a plan, or until its last turn after the 15th tool call ends. Every reply is cached by the client and every
row appended as it arrives."""

import json
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal, Protocol

from jsonrag.contracts import Frozen, UnitGraph
from jsonrag_eval.clients import ChatMessage, ToolSpec
from jsonrag_eval.pinned import Completion, ToolCall, ToolCallRejected
from p2_assembly.serialisations import Serialisation
from p3_agent.cells import CELLS, PLAN_FORM
from p3_agent.lists import SERIALISATION, Entry, Renders, build_list
from p3_agent.stage_3a import Choice, choice_for
from p3_agent.tools import OperationIndex, answer_call, describe_tool

TOOL_CALL_LIMIT = 15
WHOLE_SPEC_LIMIT_TOKENS = 30_000
LIMIT_MESSAGE = f"No more tool calls will be answered. Your next reply must be your plan: only a JSON object of the form {PLAN_FORM}."


class AgentModel(Protocol):
    """What the loop needs of a model: a pinned ChatClient, or a scripted fake."""

    def call(self, messages: Sequence[ChatMessage], tag: str = "", tools: Sequence[ToolSpec] = ()) -> Completion: ...


class CallRecord(Frozen):
    name: str
    arguments: str
    is_error: bool


class AgentRow(Frozen):
    """One finished task. `plan` is the final reply, None when the last turn asked for tools instead (outcome
    "no plan"); an outcome "n/a" is a cell that cannot run on this specification and made no call."""

    task: str
    cell: str
    model: str
    outcome: Literal["plan", "no plan", "n/a"]
    plan: str | None
    calls: tuple[CallRecord, ...]
    refused_calls: int
    llm_calls: int
    prompt_tokens: int
    output_tokens: int
    cost: float
    providers: tuple[str, ...]
    seconds: float
    flagged: tuple[
        str, ...
    ] = ()  # operations sent unexpanded and flagged (requirement 4), by pointer, in the order sent
    is_rejected: bool = False  # the provider refused the model's unparseable tool call; outcome "no plan" (Addendum 8)


def history_form(call: ToolCall) -> ToolCall:
    """The call as the conversation carries it back (Addendum 10). Arguments that do not parse go back wrapped, as
    {"unparsable_arguments": "<the exact text>"}, because a provider may refuse a history holding them (Crusoe does).
    The call was already answered, from its own text, with the error requirement 56 gives; it is never split or
    repaired, so the model reads its own call and that error."""
    try:
        json.loads(call.arguments)
    except ValueError:
        return call.model_copy(update={"arguments": json.dumps({"unparsable_arguments": call.arguments})})
    return call


def append_row(path: Path, row: AgentRow) -> None:
    """One line, written and flushed as the row arrives, so a crash loses at most the task in flight."""
    with path.open("a", encoding="utf-8") as rows:
        rows.write(row.model_dump_json() + "\n")


class SizeClassList:
    """The `build_list` the list-building cells (implicit, hybrid, retriever-tool) take: the list of the query's ranking
    under the budget and rule chosen for the specification's size class (requirement 60), in the cell's serialisation.
    `entries` is the list as results, so a run can record the flagged ones; calling it gives the text sent."""

    def __init__(
        self,
        graph: UnitGraph,
        choices: Sequence[Choice],
        rank: Callable[[str], Sequence[str]],
        serialisation: Serialisation = SERIALISATION,
        renders: Renders | None = None,
    ) -> None:
        self.graph = graph
        self.choice = choice_for(choices, graph)
        self.rank = rank
        self.serialisation: Serialisation = serialisation
        self.renders = renders

    def entries(self, query: str) -> list[Entry]:
        return build_list(
            self.graph, self.rank(query), self.choice.budget, self.choice.rule, self.serialisation, self.renders
        )

    def __call__(self, query: str) -> str:
        return "\n".join(entry.text for entry in self.entries(query))


def size_class_list(
    graph: UnitGraph,
    choices: Sequence[Choice],
    rank: Callable[[str], Sequence[str]],
    serialisation: Serialisation = SERIALISATION,
    renders: Renders | None = None,
) -> SizeClassList:
    """get_operation does not use it. The minified cell passes "minified" (requirement 27). `renders` is the run's
    render cache (`lists.Renders`)."""
    return SizeClassList(graph, choices, rank, serialisation, renders)


def run_agent_task(
    model: AgentModel,
    model_name: str,
    cell_name: str,
    task: str,
    query: str,
    *,
    index: OperationIndex,
    card: str,
    build_list: Callable[[str], str],
    tag: str = "",
) -> AgentRow:
    """The task's row. card is the specification's spec card; build_list gives the budgeted list for a query, which
    implicit and hybrid inject for the task's query and retriever-tool returns for the model's. A pinned client's
    RunPaused (OffPinProvider is one) propagates with no row, so a resume sends the request again and answers every call
    already made from the response cache."""
    cell = CELLS[cell_name]
    flagged: dict[str, None] = {}  # insertion-ordered set of the pointers sent unexpanded and flagged

    def listed(query: str) -> str:
        if not isinstance(build_list, SizeClassList):
            return build_list(query)
        entries = build_list.entries(query)
        flagged.update((entry.operation.partition("#")[2], None) for entry in entries if entry.is_flagged)
        return "\n".join(entry.text for entry in entries)

    started = time.monotonic()
    if cell.has_spec and index.whole_tokens > WHOLE_SPEC_LIMIT_TOKENS:
        return AgentRow(
            task=task,
            cell=cell_name,
            model=model_name,
            outcome="n/a",
            plan=None,
            calls=(),
            refused_calls=0,
            llm_calls=0,
            prompt_tokens=0,
            output_tokens=0,
            cost=0.0,
            providers=(),
            seconds=0.0,
        )
    system = f"{cell.system}\n\n{index.whole_text}" if cell.has_spec else cell.system
    parts = [*([card] if cell.has_card else []), *([listed(query)] if cell.has_list else []), f"Task: {query}"]
    messages = [ChatMessage(role="system", content=system), ChatMessage(role="user", content="\n\n".join(parts))]
    tools = [describe_tool(name) for name in cell.tools]
    calls: list[CallRecord] = []
    refused = prompt_tokens = output_tokens = llm_calls = 0
    cost = 0.0
    providers: set[str] = set()
    plan: str | None = None
    is_last_turn = is_rejected = False
    while True:
        try:
            reply = model.call(messages, tag, tools)
        except ToolCallRejected:
            is_rejected = True  # the model's tool call did not parse: the task ends with no plan
            break
        llm_calls += 1
        providers.add(reply.provider or "")
        if reply.usage:
            prompt_tokens += reply.usage.prompt_tokens or 0
            output_tokens += reply.usage.output_tokens or 0
            cost += reply.usage.cost or 0.0
        if not reply.tool_calls:
            plan = reply.content
            break
        if is_last_turn:
            break
        history = tuple(history_form(call) for call in reply.tool_calls)
        messages.append(ChatMessage(role="assistant", content=reply.content, tool_calls=history))
        for call in reply.tool_calls:
            if len(calls) == TOOL_CALL_LIMIT:
                refused += 1
                messages.append(ChatMessage(role="tool", content=LIMIT_MESSAGE, tool_call_id=call.id))
                continue
            answer = answer_call(call, cell.tools, index, listed, is_pointers=cell.is_pointers)
            if call.name == "get_operation" and not answer.is_error:
                operation = json.loads(call.arguments)["id"].removeprefix("#")
                if index.is_flagged(operation, cell.is_pointers):
                    flagged[operation] = None
            calls.append(CallRecord(name=call.name, arguments=call.arguments, is_error=answer.is_error))
            messages.append(ChatMessage(role="tool", content=answer.text, tool_call_id=call.id))
        if len(calls) == TOOL_CALL_LIMIT:
            is_last_turn = True
            if not refused:
                messages.append(ChatMessage(role="user", content=LIMIT_MESSAGE))
    return AgentRow(
        task=task,
        cell=cell_name,
        model=model_name,
        outcome="plan" if plan is not None else "no plan",
        plan=plan,
        calls=tuple(calls),
        refused_calls=refused,
        llm_calls=llm_calls,
        prompt_tokens=prompt_tokens,
        output_tokens=output_tokens,
        cost=cost,
        providers=tuple(sorted(providers)),
        seconds=time.monotonic() - started,
        flagged=tuple(flagged),
        is_rejected=is_rejected,
    )
