"""The dry run (the P2-assembly spec, requirement 36 with Addendum 8's requirement 72): five tasks per model sent through
OpenRouter, to confirm that the routing is accepted and that each reply comes from the pinned provider, and a projection
of the whole run's cost. The run stops, and the user decides, when a request is refused under the routing or a reply
names another provider than the pin, and stops when the projection and the cost already logged pass the USD 3.00 cap
(requirement 38).

Each model gets the task and cell whose prompt is largest in that model's tokens, in that cell, and four tasks drawn
from the plan (two request, two factual) in the anchor. The replies are cached in a directory of the dry run's own, so
none serves a measured row.

The projection prices, per model, the input tokens of every distinct text the run may send: the six cells (identical
texts of one task are one call), the A/A repeats, the bridge check (gpt-oss-20b only) and the one convergence cell
whose render would cost the most. Output is priced at the larger of phase 0's p95 for the model and the dry run's
largest reply, for each of those calls. Input tokens count the messages' text in the model's own tokenizer; the chat
template's few tokens per message are not counted."""

import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from jsonrag.contracts import Frozen
from jsonrag.remote import ProviderError
from jsonrag_eval.clients import ChatMessage, ListedPrices, PinNotListed
from jsonrag_eval.pinned import PINS, Usage
from jsonrag_eval.spend import CostLog
from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.gates import DRY_RUN, Endpoint, GateRecord, GateStopped, send, write_gate_record
from p2_assembly.operation import Policy
from p2_assembly.phase_0 import SMALL_MODEL, Phase0, read_output_p95
from p2_assembly.plan_2b import Cell, Plan2b
from p2_assembly.prompts import TaskPrompts, hash_factual_prompt
from p2_assembly.serialisations import Serialisation
from p2_assembly.stage_2a import TokenCounter
from p2_assembly.tasks import SEED

SPEND_CAP_USD = 3.00
REPEAT_TAG = "A/A repeat"
DRAWN_PER_KIND = 2
COUNTER_NAMES = {  # each pinned model's name among the counter's tokenizers
    "deepseek/deepseek-v4.1-flash": "deepseek-v4.1-flash",
    "google/gemma-4-31b-it": "gemma-4-31b",
    "openai/gpt-oss-20b": "gpt-oss-20b",
}


class Planned(NamedTuple):
    """One call the run may send: the task, the cell's name, and the messages."""

    task: str
    cell: str
    messages: tuple[ChatMessage, ...]


class Inventory(NamedTuple):
    six: dict[tuple[str, Cell], tuple[ChatMessage, ...]]  # (task id, cell) of the six-cell stage
    convergence: dict[Cell, list[Planned]]  # the calls each cell the convergence could be would send
    bridge: list[Planned]


def list_convergence_candidates(plan: Plan2b) -> list[Cell]:
    """The cells the convergence cell could be: a policy and a serialisation the six cells use, in a pairing none of
    them is."""
    policies: list[Policy] = list(dict.fromkeys(cell.policy for cell in plan.cells))
    serialisations: list[Serialisation] = list(dict.fromkeys(cell.serialisation for cell in plan.cells))
    return [Cell(p, s) for p in policies for s in serialisations if Cell(p, s) not in plan.cells]


def build_inventory(
    plan: Plan2b, prompts: TaskPrompts, texts: Mapping[tuple[str, str], Mapping[Cell, str]], phase_0: Phase0
) -> Inventory:
    """`texts` holds each task operation's text under the plan's cells and under every untested pairing of their
    policies and serialisations, which `render_task_texts` makes."""
    untested = list_convergence_candidates(plan)
    six: dict[tuple[str, Cell], tuple[ChatMessage, ...]] = {}
    convergence: dict[Cell, list[Planned]] = defaultdict(list)
    for task in (*plan.request_tasks, *plan.factual_tasks):
        by_cell = texts[task.doc, task.operation]
        six.update(
            {
                (derive_task_id(task), cell): prompts.build_messages(task, by_cell[cell])
                for cell in plan.cells
                if cell in by_cell
            }
        )
        for cell in untested:
            if cell in by_cell:
                convergence[cell].append(
                    Planned(derive_task_id(task), cell.label, prompts.build_messages(task, by_cell[cell]))
                )
    bridge = [
        Planned(
            task.id,
            "phase 0 stub-minified",
            (
                ChatMessage(role="system", content=phase_0.system),
                ChatMessage(role="user", content=phase_0.build_user_text(task)),
            ),
        )
        for task in phase_0.read_tasks()
    ]
    return Inventory(six, convergence, bridge)


class Tokens:
    """A prompt's tokens in a model's own tokenizer, each distinct text counted once."""

    def __init__(self, counter: TokenCounter) -> None:
        self.counter = counter
        self.counted: dict[str, Mapping[str, int]] = {}

    def count(self, model: str, messages: Sequence[ChatMessage]) -> int:
        text = "\n".join(message.content for message in messages)
        if text not in self.counted:
            self.counted[text] = self.counter.count_others(text)
        return self.counted[text][COUNTER_NAMES[model]]


def choose_dry_run(model: str, plan: Plan2b, inventory: Inventory, tokens: Tokens) -> list[Planned]:
    """Five distinct texts (requirement 72): the model's largest prompt in its cell, then, drawn with the seed, two
    request and two factual tasks in the anchor, none of them the task already chosen."""
    (largest, cell), messages = max(inventory.six.items(), key=lambda item: tokens.count(model, item[1]))
    chosen = [Planned(largest, cell.label, messages)]
    anchor = plan.cells[0]
    draw = random.Random(SEED)
    for tasks in (plan.request_tasks, plan.factual_tasks):
        drawable = [
            task for task in sorted(tasks, key=derive_task_id) if (derive_task_id(task), anchor) in inventory.six
        ]
        drawable = [task for task in drawable if derive_task_id(task) != largest]
        for task in draw.sample(drawable, DRAWN_PER_KIND):
            chosen.append(Planned(derive_task_id(task), anchor.label, inventory.six[derive_task_id(task), anchor]))
    return chosen


class DistinctCall(NamedTuple):
    """One call the six-cell stage sends per model: the cells whose text for the task is this one, or the anchor's
    A/A repeat (`is_repeat`, which no cache answers for another call)."""

    task: str
    messages: tuple[ChatMessage, ...]
    cells: tuple[Cell, ...]
    is_repeat: bool


def list_distinct_calls(plan: Plan2b, inventory: Inventory) -> list[DistinctCall]:
    """The six-cell stage's calls, task by task: each distinct text of a task across the cells one call (requirement
    70), then the anchor's A/A repeat of that task (requirement 52). The one rule the dry run's projection and the
    measured run's loop and ceiling share."""
    anchor = plan.cells[0]
    groups: dict[str, dict[tuple[ChatMessage, ...], list[Cell]]] = {}
    for (task, cell), messages in inventory.six.items():
        groups.setdefault(task, {}).setdefault(messages, []).append(cell)
    calls: list[DistinctCall] = []
    for task, by_text in groups.items():
        calls += [DistinctCall(task, messages, tuple(cells), False) for messages, cells in by_text.items()]
        if (task, anchor) in inventory.six:
            calls.append(DistinctCall(task, inventory.six[task, anchor], (anchor,), True))
    return calls


def list_convergence_calls(inventory: Inventory) -> dict[Cell, list[Planned]]:
    """What each convergence candidate would add: its distinct texts that no cell of the six already sends for the
    task, which share that cell's call (requirement 70)."""
    sent = {(task, messages) for (task, _), messages in inventory.six.items()}
    added: dict[Cell, list[Planned]] = {}
    for cell, planned in inventory.convergence.items():
        fresh = {(call.task, call.messages): call for call in planned if (call.task, call.messages) not in sent}
        added[cell] = list(fresh.values())
    return added


def list_certain_calls(model: str, plan: Plan2b, inventory: Inventory) -> list[Planned]:
    """What the run sends whichever way the decision falls: each distinct text of a task across the six cells (requirement
    70), the anchor's A/A repeat of each task, and for gpt-oss-20b the bridge check."""
    calls = [
        Planned(call.task, REPEAT_TAG if call.is_repeat else call.cells[0].label, call.messages)
        for call in list_distinct_calls(plan, inventory)
    ]
    return [*calls, *(inventory.bridge if model == SMALL_MODEL else [])]


class ModelProjection(Frozen):
    model: str
    calls: int
    input_tokens: int
    output_tokens_per_call: int
    input_usd: float
    output_usd: float


def project(model: str, calls: Sequence[Planned], tokens: Tokens, prices: ListedPrices, output: int) -> ModelProjection:
    input_tokens = sum(tokens.count(model, call.messages) for call in calls)
    return ModelProjection(
        model=model,
        calls=len(calls),
        input_tokens=input_tokens,
        output_tokens_per_call=output,
        input_usd=input_tokens * prices.prompt,
        output_usd=len(calls) * output * prices.completion,
    )


def project_model(
    model: str, plan: Plan2b, inventory: Inventory, tokens: Tokens, prices: ListedPrices, output: int
) -> ModelProjection:
    """The certain calls plus the convergence cell that would cost most."""
    certain = project(model, list_certain_calls(model, plan, inventory), tokens, prices, output)
    candidates = [project(model, calls, tokens, prices, output) for calls in list_convergence_calls(inventory).values()]
    worst = max(candidates, key=lambda c: c.input_usd + c.output_usd, default=None)
    if worst is None:
        return certain
    return ModelProjection(
        model=model,
        calls=certain.calls + worst.calls,
        input_tokens=certain.input_tokens + worst.input_tokens,
        output_tokens_per_call=output,
        input_usd=certain.input_usd + worst.input_usd,
        output_usd=certain.output_usd + worst.output_usd,
    )


def read_prices(endpoint: Endpoint) -> dict[str, ListedPrices]:
    """The listed price of each pinned endpoint; GateStopped when one is not listed, since the run would not know
    what it spends."""
    try:
        return {model: endpoint.factory.listed_prices(endpoint.api_key, model, endpoint.base_url) for model in PINS}
    except (PinNotListed, ProviderError) as unlisted:
        raise GateStopped(f"the pinned endpoint's price is not listed: {unlisted}") from unlisted


class DryCall(Frozen):
    model: str
    task: str
    cell: str
    provider: str | None
    resolved_model: str | None
    prompt_tokens: int | None  # what the reply billed, whether sent now or answered from the dry run's cache
    output_tokens: int | None
    reasoning_tokens: int | None
    cost_usd: float | None


class DryRunRecord(GateRecord):
    stop: str
    calls: list[DryCall]
    projections: list[ModelProjection]
    logged_usd: float
    projected_usd: float  # the logged cost and the three projections
    cap_usd: float
    prompts: dict[str, str]  # sha256 of the factual prompt


def run_dry_run(
    endpoint: Endpoint,
    plan: Plan2b,
    inventory: Inventory,
    counter: TokenCounter,
    cost_log: CostLog,
    directory: Path,
) -> DryRunRecord:
    """Sends the dry run's calls, projects the run's cost, records the result in `directory` and returns it; raises
    the GateStopped, after recording, when the run stops. A RunPaused pauses the run: it propagates with no record,
    and a rerun resumes from the dry run's cache, whose replies keep the usage they billed."""
    tokens = Tokens(counter)
    calls: list[DryCall] = []
    projections: list[ModelProjection] = []
    output_p95 = read_output_p95()
    stopped: GateStopped | None = None
    try:
        prices = read_prices(endpoint)
        for model in PINS:
            client = endpoint.make_client(model, directory / "dry_run_cache")
            for planned in choose_dry_run(model, plan, inventory, tokens):
                reply = send(client, model, planned.messages)
                usage = reply.usage or Usage()
                calls.append(
                    DryCall(
                        model=model,
                        task=planned.task,
                        cell=planned.cell,
                        provider=reply.provider,
                        resolved_model=reply.model,
                        prompt_tokens=usage.prompt_tokens,
                        output_tokens=usage.output_tokens,
                        reasoning_tokens=usage.reasoning_tokens,
                        cost_usd=usage.cost,
                    )
                )
        for model in PINS:
            largest = max((call.output_tokens or 0 for call in calls if call.model == model), default=0)
            output = max(output_p95[model], largest)
            projections.append(project_model(model, plan, inventory, tokens, prices[model], output))
    except GateStopped as caught:
        stopped = caught
    projected = cost_log.total + sum(p.input_usd + p.output_usd for p in projections)
    if projections and projected > SPEND_CAP_USD:
        stopped = GateStopped(
            f"the run projects USD {projected:.2f} with USD {cost_log.total:.2f} logged, "
            f"over the cap of USD {SPEND_CAP_USD:.2f}"
        )
    record = DryRunRecord(
        has_passed=stopped is None,
        stop=str(stopped or ""),
        calls=calls,
        projections=projections,
        logged_usd=cost_log.total,
        projected_usd=projected,
        cap_usd=SPEND_CAP_USD,
        prompts={"factual": hash_factual_prompt()},
    )
    write_gate_record(record, directory / DRY_RUN)
    if stopped:
        raise stopped
    return record
