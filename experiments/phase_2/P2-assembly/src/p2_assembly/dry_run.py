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
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import NamedTuple, Protocol

from jsonrag.remote import ProviderError
from jsonrag_eval.clients import ChatMessage, ListedPrices, PinNotListed
from jsonrag_eval.pinned import PINS
from jsonrag_eval.spend import CostLog
from p2_assembly.gates import DRY_RUN, Endpoint, GateStopped, send, write_record
from p2_assembly.operation import Policy
from p2_assembly.phase_0 import SMALL_MODEL, Phase0, read_output_p95
from p2_assembly.plan_2b import Cell, Plan2b
from p2_assembly.prompts import TaskPrompts, task_id
from p2_assembly.serialisations import Serialisation
from p2_assembly.tasks import SEED

SPEND_CAP_USD = 3.00
DRAWN_PER_KIND = 2
TOKENIZERS = {  # each pinned model's name for the counter's tokenizers
    "deepseek/deepseek-v4.1-flash": "deepseek-v4.1-flash",
    "google/gemma-4-31b-it": "gemma-4-31b",
    "openai/gpt-oss-20b": "gpt-oss-20b",
}


class ModelCounter(Protocol):
    def count_others(self, text: str) -> Mapping[str, int]: ...


class Planned(NamedTuple):
    """One call the run may send: the task, the cell's name, and the messages."""

    task: str
    cell: str
    messages: tuple[ChatMessage, ...]


class Inventory(NamedTuple):
    six: dict[tuple[str, Cell], tuple[ChatMessage, ...]]  # (task id, cell) of the six-cell stage
    convergence: dict[Cell, list[Planned]]  # the calls each cell the convergence could be would send
    bridge: list[Planned]


def name_cell(cell: Cell) -> str:
    return f"{cell.policy} + {cell.serialisation}"


def convergence_candidates(plan: Plan2b) -> list[Cell]:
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
    untested = convergence_candidates(plan)
    six: dict[tuple[str, Cell], tuple[ChatMessage, ...]] = {}
    convergence: dict[Cell, list[Planned]] = defaultdict(list)
    for task in (*plan.request_tasks, *plan.factual_tasks):
        by_cell = texts[task.doc, task.operation]
        six.update(
            {(task_id(task), cell): prompts.messages(task, by_cell[cell]) for cell in plan.cells if cell in by_cell}
        )
        for cell in untested:
            if cell in by_cell:
                convergence[cell].append(Planned(task_id(task), name_cell(cell), prompts.messages(task, by_cell[cell])))
    bridge = [
        Planned(
            task.id,
            "phase 0 stub-minified",
            (
                ChatMessage(role="system", content=phase_0.system),
                ChatMessage(role="user", content=phase_0.user_text(task)),
            ),
        )
        for task in phase_0.tasks()
    ]
    return Inventory(six, convergence, bridge)


class Tokens:
    """A prompt's tokens in a model's own tokenizer, each distinct text counted once."""

    def __init__(self, counter: ModelCounter) -> None:
        self.counter = counter
        self.counted: dict[str, Mapping[str, int]] = {}

    def of(self, model: str, messages: Sequence[ChatMessage]) -> int:
        text = "\n".join(message.content for message in messages)
        if text not in self.counted:
            self.counted[text] = self.counter.count_others(text)
        return self.counted[text][TOKENIZERS[model]]


def choose_dry_run(model: str, plan: Plan2b, inventory: Inventory, tokens: Tokens) -> list[Planned]:
    """The model's largest prompt in its cell, then the drawn tasks in the anchor."""
    (largest, cell), messages = max(inventory.six.items(), key=lambda item: tokens.of(model, item[1]))
    chosen = [Planned(largest, name_cell(cell), messages)]
    draw = random.Random(SEED)
    for tasks in (plan.request_tasks, plan.factual_tasks):
        for task in draw.sample(sorted(tasks, key=task_id), DRAWN_PER_KIND):
            chosen.append(Planned(task_id(task), name_cell(plan.cells[0]), inventory.six[task_id(task), plan.cells[0]]))
    return chosen


def certain_calls(model: str, plan: Plan2b, inventory: Inventory) -> list[Planned]:
    """What the run sends whichever way the decision falls: each distinct text of a task across the six cells (requirement
    70), the anchor's A/A repeat of each task, and for gpt-oss-20b the bridge check."""
    calls: list[Planned] = []
    seen: set[tuple[str, tuple[ChatMessage, ...]]] = set()
    for (task, cell), messages in inventory.six.items():
        if (task, messages) not in seen:
            seen.add((task, messages))
            calls.append(Planned(task, name_cell(cell), messages))
        if cell == plan.cells[0]:
            calls.append(Planned(task, "A/A repeat", messages))
    return [*calls, *(inventory.bridge if model == SMALL_MODEL else [])]


@dataclass(frozen=True)
class ModelProjection:
    model: str
    calls: int
    input_tokens: int
    output_tokens_per_call: int
    input_usd: float
    output_usd: float


def project(model: str, calls: Sequence[Planned], tokens: Tokens, prices: ListedPrices, output: int) -> ModelProjection:
    input_tokens = sum(tokens.of(model, call.messages) for call in calls)
    return ModelProjection(
        model, len(calls), input_tokens, output, input_tokens * prices.prompt, len(calls) * output * prices.completion
    )


def project_model(
    model: str, plan: Plan2b, inventory: Inventory, tokens: Tokens, prices: ListedPrices, output: int
) -> ModelProjection:
    """The certain calls plus the convergence cell that would cost most."""
    certain = project(model, certain_calls(model, plan, inventory), tokens, prices, output)
    candidates = [project(model, calls, tokens, prices, output) for calls in inventory.convergence.values()]
    worst = max(candidates, key=lambda c: c.input_usd + c.output_usd, default=None)
    if worst is None:
        return certain
    return ModelProjection(
        model,
        certain.calls + worst.calls,
        certain.input_tokens + worst.input_tokens,
        output,
        certain.input_usd + worst.input_usd,
        certain.output_usd + worst.output_usd,
    )


def read_prices(endpoint: Endpoint) -> dict[str, ListedPrices]:
    """The listed price of each pinned endpoint; GateStopped when one is not listed, since the run would not know
    what it spends."""
    try:
        return {model: endpoint.factory.listed_prices(endpoint.api_key, model, endpoint.base_url) for model in PINS}
    except (PinNotListed, ProviderError) as unlisted:
        raise GateStopped(f"the pinned endpoint's price is not listed: {unlisted}") from unlisted


@dataclass(frozen=True)
class DryCall:
    model: str
    task: str
    cell: str
    provider: str | None
    resolved_model: str | None
    output_tokens: int | None


@dataclass(frozen=True)
class DryRunRecord:
    passed: bool
    stop: str
    calls: list[DryCall]
    projections: list[ModelProjection]
    logged_usd: float
    projected_usd: float  # the logged cost and the three projections
    cap_usd: float


def run_dry_run(
    endpoint: Endpoint,
    plan: Plan2b,
    inventory: Inventory,
    counter: ModelCounter,
    cost_log: CostLog,
    directory: Path,
) -> DryRunRecord:
    """Sends the dry run's calls, projects the run's cost, records the result in `directory` and returns it; raises
    GateStopped, after recording, when the run stops."""
    tokens = Tokens(counter)
    calls: list[DryCall] = []
    projections: list[ModelProjection] = []
    output_p95 = read_output_p95()
    stop = ""
    try:
        prices = read_prices(endpoint)
        for model in PINS:
            client = endpoint.client(model, directory / "dry_run_cache")
            for planned in choose_dry_run(model, plan, inventory, tokens):
                reply = send(client, model, planned.messages)
                calls.append(
                    DryCall(model, planned.task, planned.cell, reply.provider, reply.model, client.output_tokens)
                )
        for model in PINS:
            largest = max((call.output_tokens or 0 for call in calls if call.model == model), default=0)
            output = max(output_p95[model], largest)
            projections.append(project_model(model, plan, inventory, tokens, prices[model], output))
    except GateStopped as stopped:
        stop = str(stopped)
    projected = cost_log.total + sum(p.input_usd + p.output_usd for p in projections)
    if projections and projected > SPEND_CAP_USD:
        stop = f"the run projects USD {projected:.2f} with USD {cost_log.total:.2f} logged, over the cap of USD {SPEND_CAP_USD:.2f}"
    record = DryRunRecord(not stop, stop, calls, projections, cost_log.total, projected, SPEND_CAP_USD)
    write_record(directory, DRY_RUN, asdict(record))
    if stop:
        raise GateStopped(stop)
    return record
