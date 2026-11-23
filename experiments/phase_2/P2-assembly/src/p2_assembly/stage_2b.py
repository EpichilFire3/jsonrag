"""Stage 2b's run loop (the P2-assembly spec, requirements 17, 38, 40, 45, 52, 53, 64, 70, 71 and 81): every task of the frozen
plan goes through every cell on each pinned model, and the anchor is repeated as its own call for the A/A noise floor.
Nothing is graded here.

Each row is one task, cell and model: 7 per task and model with six cells, the repeat included. Two cells whose text
for a task is byte-identical share one call and each row names the reply it shares; the repeat is always its own call,
stored in the response cache under a key of its own, so a resumed run answers it from the cache and never sends it
again. A row names the model and the provider that served it and carries the call's record: the finish reason, usage
and cost, when it was sent, how long it took, its attempts, and whether the cache answered it.

No row is written until `require_gates` passes. The stage's ceiling is measured: a seeded 10% of the tasks run first,
every call they make, the mean duration per call is taken over the calls the stage may send (the convergence cell's
included, at its largest) and the ceiling is 120% of that, to the whole minute, its clock started with the sample.
The ceiling, the stage and call reached, the logged cost and the state are recorded in `run_status.json`, which a rerun
reads: a paused run (a provider that did not answer) resumes from the response cache with the ceiling it recorded and
the time it had left, and a run that stopped, at the ceiling, at a stall, at the spend cap, on a reply from another
provider than the pin or on a call refused at once, keeps its rows and chooses no default. A ceiling above
MAXIMUM_MINUTES pauses the run, once the sample has set it and again on every resume. Only a paused run resumes
(and a "running" one a crash left, with the time persisted as each call was recorded): a rerun over a stopped or
complete run is refused with RunRefused before anything is written, its record untouched.

The convergence cell runs after the decision rule names it (`run_convergence`), in the same run directory and as one
more stage of the same run: the recorded ceiling and the time already spent carry over (no new sample), the same
response cache answers a text identical to a six-cell text, no A/A repeat is sent, its rows are appended to the same
rows file under the cell's label and the status is written with the stage "convergence cell"."""

import hashlib
import json
import math
import os
import statistics
import time
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Literal, NamedTuple

from pydantic import ValidationError

from jsonrag.contracts import Frozen
from jsonrag_eval.clients import ChatMessage
from jsonrag_eval.pinned import PINS, Completion, RunPaused, Usage
from jsonrag_eval.spend import CostLog
from p2_assembly.ceiling import ceiling_minutes, current_commit, draw_sample
from p2_assembly.dry_run import REPEAT_TAG, Inventory, list_convergence_calls, list_distinct_calls
from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.gates import Endpoint, GateStopped, require_gates, send
from p2_assembly.plan_2b import Cell, Plan2b
from p2_assembly.stage_limits import StageLimits, StageStopped
from p2_assembly.tasks import RequestTask

ROWS = "measured_rows.jsonl"
STATUS = "run_status.json"
CACHE = "response_cache"
CEILING_STAGE = "ceiling sample"
SIX_CELL_STAGE = "six-cell stage"
CONVERGENCE_STAGE = "convergence cell"
MAXIMUM_MINUTES = 300  # requirements 81 and 94: changes only by an addendum to the card, never by an option
STALL_SECONDS = 600.0  # requirement 40's ten minutes without progress
PROGRESS_EVERY = 50

State = Literal["running", "paused", "stopped", "complete"]
Kind = Literal["request", "factual"]


class RunRefused(Exception):
    """A rerun over a run that is not to resume: `state` is the recorded "stopped" or "complete", `reason` its recorded
    reason. Raised before anything is written, so the run's record stays as the stop left it."""

    def __init__(self, directory: Path, state: State, reason: str) -> None:
        super().__init__(
            f"the run recorded in {directory} is {state}{f' ({reason})' if reason else ''}; it does not resume"
        )
        self.state: State = state
        self.reason = reason


class CeilingOverMaximum(Exception):
    """The measured ceiling is above the stage's maximum (requirement 81): the run pauses."""


class RunPlanChanged(RunRefused):
    """A rerun under a plan other than the one the recorded run was started with: refused like a stopped run, with the
    record untouched."""

    def __init__(self, directory: Path, state: State) -> None:
        Exception.__init__(self, f"the run recorded in {directory} belongs to another plan")
        self.state = state
        self.reason = "another plan"


class ConvergenceRefused(Exception):
    """The convergence cell cannot run: the run's six-cell stage is not complete, or the cell is not one the plan's cells
    and the render inventory make. Raised before anything is written."""


class RunRecordError(Exception):
    """The run's status or rows file cannot be read: it names the path."""


class MeasuredRow(Frozen):
    """One task in one cell on one model. `cell` is the cell's label; the anchor's repeat has the anchor's label and
    `is_repeat`. `call` names the call that served it, `shared_with` the other cells' rows that reply also serves."""

    task: str
    kind: Kind
    cell: str
    is_repeat: bool
    model: str
    served_model: str | None
    provider: str
    call: str
    shared_with: tuple[str, ...]
    content: str
    finish_reason: str | None
    usage: Usage | None  # a shared reply's cost is on each row it serves, and was logged once
    from_cache: bool
    sent_at: str | None
    duration_seconds: float | None
    attempts: int | None


class RunStatus(Frozen):
    """Where the run is: `reason` and `stage` and `call` say why and where a paused or stopped run ended, and the
    ceiling is None until the sample has set it."""

    state: State
    reason: str
    stage: str
    call: str
    cost_usd: float
    commit: str
    plan_hash: str
    ceiling_minutes: int | None
    estimate_seconds: float | None
    elapsed_seconds: float


class Call(NamedTuple):
    """One request to each model, serving the rows of `cells`."""

    task: str
    kind: Kind
    messages: tuple[ChatMessage, ...]
    cells: tuple[str, ...]
    tag: str  # REPEAT_TAG for the anchor's repeat, never sent

    @property
    def id(self) -> str:
        return f"{self.task} {self.cells[0]}{' ' + self.tag if self.tag else ''}"


def _map_kinds(plan: Plan2b) -> dict[str, Kind]:
    return {
        derive_task_id(task): "request" if isinstance(task, RequestTask) else "factual"
        for task in (*plan.request_tasks, *plan.factual_tasks)
    }


def list_convergence_run(plan: Plan2b, inventory: Inventory, cell: Cell) -> list[Call]:
    """The convergence cell's calls: one per task operation with a render, under the cell's label, and no repeat. A text
    the six cells already sent is a call of its own here, answered from the response cache (requirement 70).
    ConvergenceRefused when the cell is not one the inventory made."""
    planned = inventory.convergence.get(cell)
    if not planned or cell in plan.cells:
        raise ConvergenceRefused(f"{cell.label} is not a convergence cell of this plan's inventory")
    kinds = _map_kinds(plan)
    return [Call(call.task, kinds[call.task], call.messages, (cell.label,), "") for call in planned]


def list_calls(plan: Plan2b, inventory: Inventory) -> list[Call]:
    """The calls of the six-cell stage in task order, a task's cells with identical text one call, then its repeat."""
    kinds = _map_kinds(plan)
    distinct = sorted(
        list_distinct_calls(plan, inventory), key=lambda call: call.task
    )  # stable: a repeat follows its task
    return [
        Call(
            call.task,
            kinds[call.task],
            call.messages,
            tuple(cell.label for cell in call.cells),
            REPEAT_TAG if call.is_repeat else "",
        )
        for call in distinct
    ]


def count_convergence_calls(inventory: Inventory) -> int:
    """The calls per model the convergence cell could add: those of the pairing that would add most."""
    return max((len(added) for added in list_convergence_calls(inventory).values()), default=0)


def extrapolate(durations: list[float], calls: int) -> tuple[float, int]:
    """The stage's seconds from the mean duration per call, and its ceiling in minutes (requirement 64)."""
    estimate = (statistics.fmean(durations) if durations else 0.0) * calls
    return estimate, ceiling_minutes(estimate)


def hash_plan(plan: Plan2b) -> str:
    return hashlib.sha256(json.dumps(asdict(plan), sort_keys=True).encode()).hexdigest()


def read_status(directory: Path) -> RunStatus | None:
    path = directory / STATUS
    if not path.is_file():
        return None
    try:
        return RunStatus.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, UnicodeDecodeError) as error:
        raise RunRecordError(f"the run status at {path} is unreadable ({type(error).__name__}: {error})") from error


def read_rows(directory: Path) -> list[MeasuredRow]:
    path = directory / ROWS
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise RunRecordError(f"{path} is unreadable ({error})") from error
    # A write cut short leaves a last line with no newline: it is not a row.
    rows: list[MeasuredRow] = []
    for number, line in enumerate(text.split("\n")[:-1], start=1):
        try:
            rows.append(MeasuredRow.model_validate_json(line))
        except ValidationError as error:
            raise RunRecordError(f"row {number} of {path} is unreadable ({type(error).__name__}: {error})") from error
    return rows


class _Stage:
    """One run of the stage: its clients, its limits and what it has done."""

    def __init__(
        self,
        endpoint: Endpoint,
        plan: Plan2b,
        inventory: Inventory,
        directory: Path,
        cost_log: CostLog,
        clock: Callable[[], float],
        stall_seconds: float,
        report: Callable[[str], None],
        convergence: Cell | None = None,
    ) -> None:
        self.directory = directory
        self.convergence = convergence
        self.cost_log = cost_log
        self.clock = clock
        self.report = report
        self.plan_hash = hash_plan(plan)
        self.commit = current_commit()
        previous = read_status(directory)
        if convergence is not None and (
            previous is None or (previous.stage != CONVERGENCE_STAGE and not self._is_starting_convergence(previous))
        ):
            state = f"is {previous.state} at its {previous.stage}" if previous else "has no record"
            raise ConvergenceRefused(f"the convergence cell runs once the six-cell stage is complete; the run {state}")
        if previous and previous.state in ("stopped", "complete") and not self._is_starting_convergence(previous):
            raise RunRefused(directory, previous.state, previous.reason)
        if previous and previous.plan_hash != self.plan_hash:
            raise RunPlanChanged(directory, previous.state)
        self.ceiling = previous.ceiling_minutes if previous else None
        self.estimate = previous.estimate_seconds if previous else None
        self.elapsed_before = previous.elapsed_seconds if previous else 0.0
        self.began = clock()
        if convergence is None:
            self.calls = list_calls(plan, inventory)
            self.possible = (len(self.calls) + count_convergence_calls(inventory)) * len(PINS)
        else:
            self.calls = list_convergence_run(plan, inventory, convergence)
            self.possible = len(self.calls) * len(PINS)
        self.stage_keys = {(model, call.id) for call in self.calls for model in PINS}
        self.sampled = set(draw_sample([derive_task_id(task) for task in (*plan.request_tasks, *plan.factual_tasks)]))
        rows = self._keep_whole_calls(read_rows(directory))
        self.done = {(row.model, row.call) for row in rows}
        self.durations = {(row.model, row.call): row.duration_seconds or 0.0 for row in rows}
        if convergence is not None:
            self.stage = CONVERGENCE_STAGE
        else:
            self.stage = SIX_CELL_STAGE if self.ceiling is not None else CEILING_STAGE
        self.call = ""
        self.limits = StageLimits(self.measure_remaining(), stall_seconds, clock)
        self.clients = {
            model: endpoint.make_client(model, directory / CACHE, lambda _: self.limits.progress(self.stage))
            for model in PINS
        }

    def _is_starting_convergence(self, previous: RunStatus) -> bool:
        """The six-cell stage is complete and the convergence cell has not begun."""
        return self.convergence is not None and previous.state == "complete" and previous.stage == SIX_CELL_STAGE

    def _keep_whole_calls(self, rows: list[MeasuredRow]) -> list[MeasuredRow]:
        """The rows of the calls that have all their rows, which the file is rewritten to hold when a cut write left
        anything else; the rest of a call's rows are written again on resume, from the response cache."""
        cells = {call.id: set(call.cells) for call in self.calls}
        have: dict[tuple[str, str], set[str]] = {}
        for row in rows:
            have.setdefault((row.model, row.call), set()).add(row.cell)
        kept = [row for row in rows if cells.get(row.call, set()) <= have[row.model, row.call]]
        path = self.directory / ROWS
        text = "".join(row.model_dump_json() + "\n" for row in kept)
        if path.is_file() and path.read_text(encoding="utf-8") != text:
            _write_whole(path, text)
        return kept

    def measure_remaining(self) -> float:
        """What the ceiling leaves, none being set yet is no limit."""
        return math.inf if self.ceiling is None else self.ceiling * 60.0 - self.elapsed_before

    def write_status(self, state: State, reason: str) -> RunStatus:
        status = RunStatus(
            state=state,
            reason=reason,
            stage=self.stage,
            call=self.call,
            cost_usd=self.cost_log.total,
            commit=self.commit,
            plan_hash=self.plan_hash,
            ceiling_minutes=self.ceiling,
            estimate_seconds=self.estimate,
            elapsed_seconds=self.elapsed_before + self.clock() - self.began,
        )
        _write_whole(self.directory / STATUS, status.model_dump_json(indent=1) + "\n")
        return status

    def run(self) -> RunStatus:
        self.write_status("running", "")
        try:
            with self.limits:
                if self.convergence is None:
                    if self.ceiling is None:
                        self.send_calls([call for call in self.calls if call.task in self.sampled])
                        self.set_ceiling()
                    self.stage = SIX_CELL_STAGE
                    self.check_maximum()
                self.send_calls(self.calls)
        except CeilingOverMaximum as over:
            return self.write_status("paused", str(over))
        except StageStopped as stopped:
            self.stage = stopped.stage
            return self.write_status("stopped", stopped.reason)
        except GateStopped as stopped:
            return self.write_status("stopped", str(stopped))
        except RunPaused as paused:
            return self.write_status("paused", str(paused))
        except Exception as error:
            self.write_status("stopped", f"{type(error).__name__}: {error}")
            raise
        return self.write_status("complete", "")

    def set_ceiling(self) -> None:
        """Requirement 64: from the durations the sampled calls recorded when they were sent, which a call answered from
        the cache still carries, so a paused sample extrapolates from what was measured."""
        sampled = [self.durations[model, call.id] for call in self.calls if call.task in self.sampled for model in PINS]
        self.estimate, self.ceiling = extrapolate(sampled, self.possible)
        self.limits.budget_seconds = self.measure_remaining()
        self.write_status("running", "")
        self.report(f"2b ceiling {self.ceiling} min from {len(sampled)} sampled calls (estimate {self.estimate:.0f} s)")

    def check_maximum(self) -> None:
        """Requirement 81, checked after the sample sets the ceiling and again on every resume (requirement 87), where
        the recorded ceiling and estimate are read back."""
        assert self.ceiling is not None and self.estimate is not None
        if self.ceiling > MAXIMUM_MINUTES:
            raise CeilingOverMaximum(
                f"stage 2b projects {self.estimate / 60:.1f} min, so its ceiling of {self.ceiling} min exceeds "
                f"the maximum of {MAXIMUM_MINUTES} min"
            )

    def send_calls(self, calls: list[Call]) -> None:
        for call in calls:
            for model in PINS:
                if (model, call.id) not in self.done:
                    self.call = f"{model} {call.id}"
                    self.limits.progress(self.stage)
                    self.record(model, call, send(self.clients[model], model, call.messages, call.tag))
                    self.write_status("running", "")  # the time so far, for a rerun after a crash

    def record(self, model: str, call: Call, reply: Completion) -> None:
        assert reply.provider is not None  # `send` stops a reply that names a provider other than the pin's
        lines = []
        for label in call.cells:
            lines.append(
                MeasuredRow(
                    task=call.task,
                    kind=call.kind,
                    cell=label,
                    is_repeat=bool(call.tag),
                    model=model,
                    served_model=reply.model,
                    provider=reply.provider,
                    call=call.id,
                    shared_with=tuple(other for other in call.cells if other != label),
                    content=reply.content,
                    finish_reason=reply.finish_reason,
                    usage=reply.usage,
                    from_cache=reply.from_cache,
                    sent_at=reply.sent_at,
                    duration_seconds=reply.duration_seconds,
                    attempts=reply.attempts,
                ).model_dump_json()
                + "\n"
            )
        with (self.directory / ROWS).open("a", encoding="utf-8") as rows:
            rows.write("".join(lines))  # one write, so an interrupt leaves all of a call's rows or a cut last line
            rows.flush()
        self.done.add((model, call.id))
        self.durations[model, call.id] = reply.duration_seconds or 0.0
        finished = len(self.done & self.stage_keys) if self.convergence else len(self.done)
        if finished % PROGRESS_EVERY == 0:
            self.report(f"2b {finished} of {self.possible} calls, USD {self.cost_log.total:.4f} logged")


def _write_whole(path: Path, text: str) -> None:
    """Replaces the file at once, so an interrupt leaves the old content or the new."""
    partial = path.with_suffix(path.suffix + ".partial")
    partial.write_text(text, encoding="utf-8")
    os.replace(partial, path)


def run_stage_2b(
    endpoint: Endpoint,
    plan: Plan2b,
    inventory: Inventory,
    directory: Path,
    cost_log: CostLog,
    clock: Callable[[], float] = time.monotonic,
    stall_seconds: float = STALL_SECONDS,
    report: Callable[[str], None] = print,
) -> RunStatus:
    """Runs the stage in `directory`, which holds the gates' records, and returns the status it ended in, written to
    `run_status.json` as the rows are to `measured_rows.jsonl`. GateError, before any row, when a gate did not pass.
    A rerun resumes a paused run with the ceiling it recorded and the time it had left; RunRefused, before anything is
    written, when the recorded run is stopped or complete. Any other error stops the run, recorded, and is raised."""
    require_gates(directory)
    return _Stage(endpoint, plan, inventory, directory, cost_log, clock, stall_seconds, report).run()


def run_convergence(
    endpoint: Endpoint,
    plan: Plan2b,
    inventory: Inventory,
    directory: Path,
    cell: Cell,
    cost_log: CostLog,
    clock: Callable[[], float] = time.monotonic,
    stall_seconds: float = STALL_SECONDS,
    report: Callable[[str], None] = print,
) -> RunStatus:
    """Runs the convergence `cell` once, over the same tasks and models, in the run's own directory (requirement 64's
    one ceiling, requirement 70's one cache) and returns the status it ended in, stage "convergence cell". It sends no
    A/A repeat and takes no new sample: the recorded ceiling and the time already spent carry over. ConvergenceRefused,
    before anything is written, unless the six-cell stage is complete (or this stage is paused, which resumes);
    RunRefused when this stage has stopped or completed. Pauses, stops and errors are recorded as `run_stage_2b`'s."""
    require_gates(directory)
    return _Stage(endpoint, plan, inventory, directory, cost_log, clock, stall_seconds, report, cell).run()
