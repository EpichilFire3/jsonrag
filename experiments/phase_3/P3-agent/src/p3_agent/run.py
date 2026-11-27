"""The P3 run (the P3-agent spec, requirements 23, 27, 34 to 39, 46, 47 and 73): the preflight and the free run-start
checks, stage 3a, the screen with its first slice as the dry run, converge, the decisions between them and the verdict,
each stage writing its results when it ends. There is no W-REST stage (Addendum 4); the posterity stage is PAG-10's.

Every stop is a pause that keeps every row: the cap, a projection over the remaining cap, a stage over its wall-clock
limit, a stall, the pinned provider down or off its pin, a call that used all its attempts, a failed drift check. A
resume re-runs the free run-start checks before any paid call, skips every finished stage and every appended row, and
the response cache answers what was already sent, so no call is paid for twice. A run paused at the cap or on a
projection resumes only under a cap the user raised; the run never raises its own.

The run calls its pieces (`Pieces`): the recorded run builds them from the corpus and the pinned clients, a test from
fixtures and a scripted model."""

import json
import random
import time
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean
from typing import Literal, NamedTuple, get_args

from jsonrag.contracts import Frozen
from jsonrag.preflight import PreflightStep, run_preflight
from jsonrag.run_start import PauseRecord, RunStartFailed, check_run_start, record_pause, resume_run
from jsonrag.stage_limits import RunPaused, StageLimits, wall_clock_limit
from jsonrag_eval.clients import ListedPrices
from jsonrag_eval.pinned import PINS, OffPinProvider, ResponseCache
from jsonrag_eval.spend import CostLog, SpendCapReached
from p2_assembly.dry_run import REPEAT_TAG
from p2_assembly.recorded_run import read_last_paid_at, wait_for_settlement
from p2_assembly.serialisations import Serialisation
from p3_agent.agent_task import AgentModel, AgentRow, run_agent_task
from p3_agent.cells import CELLS
from p3_agent.tools import OperationIndex

CAP_USD = 8.00  # requirement 34, approved at Gate 1
SCREEN_MODELS = ("deepseek/deepseek-v4.1-flash", "openai/gpt-oss-20b")
CONVERGE_MODELS = tuple(PINS)
# The cells that can lead (requirement 24); the first slice prices converge at their mean per-task cost (requirement 68).
LEADING_CELLS = ("implicit", "explicit", "card+tools", "hybrid", "retriever-tool")
SLICE_PER_WORKLOAD = 5  # requirement 35: 10 tasks per cell per model, 5 W-GURU and 5 W-BIG
REPEAT_PER_WORKLOAD = 50  # requirement 27: the A/A repeat on 100 converge tasks
CAP_REASONS = ("cap", "projection over cap")

Stage = Literal[
    "preflight", "stage 3a", "first slice", "screen", "screen decision", "converge", "converge decision", "verdict"
]
STAGES: tuple[Stage, ...] = get_args(Stage)
PAID_STAGES: tuple[Stage, ...] = ("stage 3a", "first slice", "screen", "converge")

STATE = "run.json"
PAUSE = "pause.json"
COSTS = "costs.tsv"
ROWS = "rows.jsonl"
SCREEN_CHOICE = "screen_decision.json"
CONVERGE_CHOICE = "converge_decision.json"


class AgentTask(Frozen):
    id: str
    workload: str
    style: str
    operations: int


class TaskSets(Frozen):
    """The frozen screen and converge sets, each in the recorded seed's order (requirement 16, Addendum 4)."""

    seed: int
    screen: tuple[AgentTask, ...]
    converge: tuple[AgentTask, ...]


class Arm(Frozen):
    """One configuration a stage runs: a cell in a serialisation, its replies cached under its tag (empty: the label and model, so no two arms share a reply). `label` names it in
    the rows: the cell in the screen; anchor, minified, runner-up or repeat in converge."""

    label: str
    cell: str
    serialisation: Serialisation = "unquoted"
    tag: str = ""


class Slot(NamedTuple):
    arm: Arm
    model: str
    task: AgentTask


class RunRow(Frozen):
    stage: Stage
    arm: str
    serialisation: Serialisation
    row: AgentRow


class TaskInputs(NamedTuple):
    """What one task sends in one serialisation: the query, its specification's index, spec card and list builder."""

    query: str
    index: OperationIndex
    card: str
    build_list: Callable[[str], str]


class ScreenChoice(Frozen):
    lead: str
    runner_up: str | None


class ConvergeChoice(Frozen):
    """The default configuration and any second one for small models, each a converge arm's label."""

    default: str
    small_models: str | None


class RunState(Frozen):
    balance_before: float
    cap: float  # the cap in force
    finished: tuple[Stage, ...] = ()
    balance_after: float | None = None
    has_settled: bool | None = None


class StageResult(Frozen):
    stage: Stage
    rows: int
    cost_usd: float
    seconds: float
    limit_seconds: float | None  # None: the stall rule only


class Projection(NamedTuple):
    cost: float
    seconds: float


class Outcome(NamedTuple):
    status: Literal["complete", "paused"]
    stage: str
    reason: str


@dataclass(frozen=True)
class Pieces:
    """What the run calls. `connect` builds a model's client over the run's cost log and response cache, so every paid
    call is logged with its model and provider; `prices` are the listed prices that price a model the screen did not
    run; the decision rules take the graded stage's rows and choose."""

    preflight: Sequence[PreflightStep]
    verify_corpus: Callable[[], Sequence[str]]
    read_balance: Callable[[], float]
    check_drift: Callable[[], None]
    run_stage_3a: Callable[[Path], None]
    connect: Callable[[str, CostLog, ResponseCache], AgentModel]
    prepare: Callable[[str, Serialisation], TaskInputs]
    prices: Mapping[str, ListedPrices]
    decide_screen: Callable[[Sequence[RunRow]], ScreenChoice]
    decide_converge: Callable[[Sequence[RunRow]], ConvergeChoice]
    write_verdict: Callable[[Path], None]


class P3Run:
    """One run in `directory`, under the cap in force `cap`; `run` goes as far as it can and says where it ended."""

    def __init__(
        self,
        directory: Path,
        task_sets: TaskSets,
        pieces: Pieces,
        cap: float = CAP_USD,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        report: Callable[[str], None] = print,
    ) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.directory = directory
        self.tasks = task_sets
        self.pieces = pieces
        self.cap = cap
        self.clock = clock
        self.sleep = sleep
        self.report = report
        self.cost_log = CostLog(directory / COSTS, cap)
        cache = ResponseCache(directory / "responses")
        self.models = {model: pieces.connect(model, self.cost_log, cache) for model in CONVERGE_MODELS}
        rows = directory / ROWS
        self.rows = (
            [RunRow.model_validate_json(line) for line in rows.read_text().splitlines()] if rows.exists() else []
        )
        self.resumed: StageLimits | None = None
        self.is_checked = False
        self.stage: Stage = STAGES[0]

    @property
    def remaining_cap(self) -> float:
        return self.cap - self.cost_log.total

    def run(self) -> Outcome:
        """RunStartFailed (a failed check, or a cap pause resumed under the same cap) and PreflightFailed propagate
        before any paid call."""
        self.start()
        stages: dict[Stage, Callable[[], None]] = {
            "preflight": self.run_preflight,
            "stage 3a": lambda: self.pieces.run_stage_3a(self.directory / "stage_3a"),
            "first slice": lambda: self.run_slots(self.slice_slots(), StageLimits(clock=self.clock)),
            "screen": self.run_screen,
            "screen decision": self.decide_screen,
            "converge": self.run_converge,
            "converge decision": self.decide_converge,
            "verdict": self.write_verdict,
        }
        try:
            for stage in STAGES:
                if stage in self.state.finished:
                    continue
                self.stage = stage
                if stage in PAID_STAGES and not self.is_checked:
                    check_run_start(
                        self.pieces.verify_corpus,
                        self.pieces.read_balance,
                        self.remaining_cap,
                        self.pieces.check_drift,
                    )
                    self.is_checked = True
                stages[stage]()
                self.save(self.state.model_copy(update={"finished": (*self.state.finished, stage)}))
        except (RunPaused, SpendCapReached, OffPinProvider) as stop:
            return self.pause(stop)
        return Outcome("complete", "verdict", "")

    def start(self) -> None:
        state_path, pause_path = self.directory / STATE, self.directory / PAUSE
        if not state_path.exists():
            self.save(RunState(balance_before=self.pieces.read_balance(), cap=self.cap))
            return
        self.state = RunState.model_validate_json(state_path.read_text())
        if pause_path.exists():
            record = PauseRecord.model_validate_json(pause_path.read_text())
            if record.reason in CAP_REASONS and self.cap <= self.state.cap:
                raise RunStartFailed(
                    "cap",
                    f"the run paused ({record.reason}) under USD {self.state.cap:.2f}; it resumes under a raised cap",
                )
            self.resumed = resume_run(
                pause_path,
                self.pieces.verify_corpus,
                self.pieces.read_balance,
                self.remaining_cap,
                self.pieces.check_drift,
            )
            self.is_checked = True
        self.save(self.state.model_copy(update={"cap": self.cap}))

    def save(self, state: RunState) -> None:
        self.state = state
        (self.directory / STATE).write_text(state.model_dump_json(indent=1) + "\n")

    def pause(self, stop: RunPaused | SpendCapReached | OffPinProvider) -> Outcome:
        """Records the pause under the stage that was running, whatever raised it, with the stage's rows so far."""
        if isinstance(stop, RunPaused) and stop.stage == self.stage:
            paused = stop
        elif isinstance(stop, RunPaused):  # a pinned client's, which names its model as the stage
            paused = RunPaused(stop.reason, self.stage, str(stop))
        else:
            paused = RunPaused("cap" if isinstance(stop, SpendCapReached) else "provider", self.stage, str(stop))
        done = self.stage_rows(self.stage)
        total = len(self.slots(self.stage)) if self.stage in ("first slice", "screen", "converge") else 0
        record_pause(self.directory / PAUSE, paused, len(done), total, sum(row.row.seconds for row in done))
        self.report(f"{paused}; logged spend USD {self.cost_log.total:.4f} of the USD {self.cap:.2f} cap")
        return Outcome("paused", self.stage, paused.reason)

    def run_preflight(self) -> None:
        times = run_preflight(self.pieces.preflight)
        (self.directory / "preflight.json").write_text(json.dumps([t.model_dump() for t in times], indent=1) + "\n")

    def slice_tasks(self) -> list[AgentTask]:
        return [
            task
            for workload in ("w-guru", "w-big")
            for task in [task for task in self.tasks.screen if task.workload == workload][:SLICE_PER_WORKLOAD]
        ]

    def slice_slots(self) -> list[Slot]:
        return self.cross([Arm(label=cell, cell=cell) for cell in CELLS], SCREEN_MODELS, self.slice_tasks())

    def screen_slots(self) -> list[Slot]:
        """The screen past its first slice, whose rows stay the screen's."""
        first = {task.id for task in self.slice_tasks()}
        rest = [task for task in self.tasks.screen if task.id not in first]
        return self.cross([Arm(label=cell, cell=cell) for cell in CELLS], SCREEN_MODELS, rest)

    def converge_slots(self, choice: ScreenChoice) -> list[Slot]:
        """The anchor, the lead minified, the runner-up when carried, and the anchor repeated under its own cache tag on
        50 W-GURU and 50 W-BIG converge tasks drawn by the recorded seed, so a resumed repeat reads its own replies."""
        arms = [
            Arm(label="anchor", cell=choice.lead),
            Arm(label="minified", cell=choice.lead, serialisation="minified"),
            *([Arm(label="runner-up", cell=choice.runner_up)] if choice.runner_up else []),
        ]
        draw = random.Random(f"{self.tasks.seed}:repeat")
        repeat = [
            task
            for workload in ("w-guru", "w-big")
            for pool in [[task for task in self.tasks.converge if task.workload == workload]]
            for task in draw.sample(pool, min(REPEAT_PER_WORKLOAD, len(pool)))
        ]
        repeat_arm = Arm(label="repeat", cell=choice.lead, tag=REPEAT_TAG)
        return [
            *self.cross(arms, CONVERGE_MODELS, self.tasks.converge),
            *self.cross([repeat_arm], CONVERGE_MODELS, repeat),
        ]

    @staticmethod
    def cross(arms: Sequence[Arm], models: Sequence[str], tasks: Sequence[AgentTask]) -> list[Slot]:
        """Task by task, so a pause mid-stage leaves every arm and model with about the same share of rows."""
        return [Slot(arm, model, task) for task in tasks for model in models for arm in arms]

    def slots(self, stage: Stage) -> list[Slot]:
        if stage == "first slice":
            return self.slice_slots()
        if stage == "screen":
            return self.screen_slots()
        return self.converge_slots(ScreenChoice.model_validate_json((self.directory / SCREEN_CHOICE).read_text()))

    def stage_rows(self, *stages: Stage) -> list[RunRow]:
        return [row for row in self.rows if row.stage in stages]

    def run_slots(self, slots: Sequence[Slot], limits: StageLimits) -> None:
        """Runs every slot not yet in the rows, appending each row as it arrives; the stage's results when it ends."""
        stage = self.stage
        done = {(row.arm, row.row.model, row.row.task) for row in self.stage_rows(stage)}
        with limits:
            for slot in slots:
                if (slot.arm.label, slot.model, slot.task.id) in done:
                    continue
                self.cost_log.check()
                inputs = self.pieces.prepare(slot.task.id, slot.arm.serialisation)
                row = RunRow(
                    stage=stage,
                    arm=slot.arm.label,
                    serialisation=slot.arm.serialisation,
                    row=run_agent_task(
                        self.models[slot.model],
                        slot.model,
                        slot.arm.cell,
                        slot.task.id,
                        inputs.query,
                        index=inputs.index,
                        card=inputs.card,
                        build_list=inputs.build_list,
                        tag=slot.arm.tag or f"{slot.arm.label}:{slot.model}",
                    ),
                )
                with (self.directory / ROWS).open("a", encoding="utf-8") as rows:
                    rows.write(row.model_dump_json() + "\n")
                self.rows.append(row)
                limits.progress(stage)
        written = self.stage_rows(stage)
        result = StageResult(
            stage=stage,
            rows=len(written),
            cost_usd=sum(row.row.cost for row in written),
            seconds=sum(row.row.seconds for row in written),
            limit_seconds=None if limits.limit_seconds == float("inf") else limits.limit_seconds,
        )
        stages = self.directory / "stages"
        stages.mkdir(exist_ok=True)
        (stages / f"{stage.replace(' ', '_')}.json").write_text(result.model_dump_json(indent=1) + "\n")

    def price(self, cells: Collection[str], model: str) -> Projection:
        """One task's cost and seconds, from the measured rows of `cells` on `model`. A model the screen did not run is
        priced by the rows' mean tokens at its listed prices, its seconds the rows' mean on the screen models."""
        rows = [row.row for row in self.stage_rows("first slice", "screen") if row.row.cell in cells]
        own = [row for row in rows if row.model == model]
        if own:
            return Projection(fmean(row.cost for row in own), fmean(row.seconds for row in own))
        listed = self.pieces.prices[model]
        cost = fmean(row.prompt_tokens for row in rows) * listed.prompt
        cost += fmean(row.output_tokens for row in rows) * listed.completion
        return Projection(cost, fmean(row.seconds for row in rows))

    def project(self, stage: Stage, slots: Sequence[Slot], priced_as: Collection[str] = ()) -> Projection:
        """The stage's slots not yet run, each priced as its cell or, with `priced_as`, as the mean of those cells."""
        done = {(row.arm, row.row.model, row.row.task) for row in self.stage_rows(stage)}
        prices = [
            self.price(priced_as or {slot.arm.cell}, slot.model)
            for slot in slots
            if (slot.arm.label, slot.model, slot.task.id) not in done
        ]
        return Projection(sum(p.cost for p in prices), sum(p.seconds for p in prices))

    def gate(self, spend: float, stage_seconds: float) -> StageLimits:
        """Pauses when the projected spend is over the remaining cap; otherwise the stage's limits: the resumed stage's
        own when its pause re-projected them from its pace, else its projected seconds x 1.25 (requirements 35 to 37)."""
        self.report(
            f"{self.stage}: projected USD {spend:.4f} for what remains, {stage_seconds:.0f} s for this stage; "
            f"remaining cap USD {self.remaining_cap:.4f}"
        )
        if spend > self.remaining_cap:
            detail = f"USD {spend:.4f} projected, USD {self.remaining_cap:.4f} of the cap remains"
            raise RunPaused("projection over cap", self.stage, detail)
        resumed = self.resumed
        if resumed is not None and resumed.stage == self.stage and resumed.limit_seconds != float("inf"):
            return StageLimits(resumed.limit_seconds, clock=self.clock)
        return StageLimits(wall_clock_limit(stage_seconds), clock=self.clock)

    def run_screen(self) -> None:
        """The screen past its first slice. Its projection adds converge without the runner-up, which may never run, the
        lead not yet known: every converge slot is priced as the mean of the cells that can lead (requirement 68)."""
        stand_in = ScreenChoice(lead=LEADING_CELLS[0], runner_up=None)  # only counts converge's slots
        rest = self.project("screen", self.screen_slots())
        converge = self.project("converge", self.converge_slots(stand_in), priced_as=LEADING_CELLS)
        self.run_slots(self.screen_slots(), self.gate(rest.cost + converge.cost, rest.seconds))

    def decide_screen(self) -> None:
        choice = self.pieces.decide_screen(self.stage_rows("first slice", "screen"))
        (self.directory / SCREEN_CHOICE).write_text(choice.model_dump_json(indent=1) + "\n")

    def run_converge(self) -> None:
        """Re-projected from the screen's rows at the actual lead, the runner-up included when carried."""
        slots = self.slots("converge")
        projected = self.project("converge", slots)
        self.run_slots(slots, self.gate(projected.cost, projected.seconds))

    def decide_converge(self) -> None:
        choice = self.pieces.decide_converge(self.stage_rows("converge"))
        (self.directory / CONVERGE_CHOICE).write_text(choice.model_dump_json(indent=1) + "\n")

    def write_verdict(self) -> None:
        """The balance after billing settles goes into the state beside the one read before the run, for the verdict."""
        settled = wait_for_settlement(self.pieces.read_balance, read_last_paid_at(self.cost_log.path), sleep=self.sleep)
        self.save(self.state.model_copy(update={"balance_after": settled.balance, "has_settled": settled.has_settled}))
        self.pieces.write_verdict(self.directory)
