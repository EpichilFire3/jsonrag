"""The P3 run (the P3-agent spec, requirements 23, 27, 34 to 39, 46, 47 and 73): the preflight and the free run-start
checks, stage 3a, the screen (its first slice's rows are screen rows, requirement 35), converge, the decisions between
them and the verdict, each step writing its results when it ends. Every row is graded and the run writes the directory
`p3_agent.verdict.read_run` reads. There is no W-REST stage (Addendum 4); the run goes from converge to posterity.

After converge's decision the posterity stage (requirements 62, 63 and 65) runs the default configuration on 50 W-BIG
converge tasks on DeepSeek with 16k rank-greedy lists, only when it builds a list; it is recorded as not applicable or,
when its projection is over the remaining cap, as skipped, and never pauses the run for that.

Every stop is a pause that keeps every row: the cap, a projection over the remaining cap, a stage over its wall-clock
limit, a stall, the pinned provider down or off its pin, a call that used all its attempts, a failed drift check. A
resume re-runs the free run-start checks before any paid call, skips every finished step and every appended row, and
the response cache answers what was already sent, so no call is paid for twice. A run paused at the cap or on a
projection resumes only under a cap the user raised; the run never raises its own.

The run calls its pieces (`Pieces`): the recorded run's are `p3_agent.recorded_run.build_pieces`, over the corpus and
the pinned clients; a test's are fixtures and a scripted model."""

import json
import random
import time
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean
from typing import Literal, NamedTuple, cast, get_args

from pydantic import TypeAdapter

from jsonrag.contracts import Frozen
from jsonrag.preflight import PreflightStep, run_preflight
from jsonrag.run_start import PauseRecord, RunStartFailed, check_run_start, record_pause, resume_run
from jsonrag.stage_limits import RunPaused, StageLimits, wall_clock_limit
from jsonrag_eval.clients import ListedPrices
from jsonrag_eval.pinned import PINS, ResponseCache
from jsonrag_eval.spend import CostLog, SpendCapReached
from p2_assembly.dry_run import REPEAT_TAG
from p2_assembly.recorded_run import read_last_paid_at, wait_for_settlement
from p2_assembly.serialisations import Serialisation
from p3_agent import decision
from p3_agent.agent_task import TOOL_CALL_LIMIT, AgentModel, AgentRow, SizeClassList, run_agent_task
from p3_agent.cells import CELLS
from p3_agent.lists import LIST_BUDGETS, SIZE_CLASSES
from p3_agent.plan_grading import AgentOutcome, PlanGrader
from p3_agent.stage_3a import Choice
from p3_agent.task_sets import TaskRow, TaskSets
from p3_agent.tools import OperationIndex
from p3_agent.verdict import (
    COST_LOG,
    MANIFEST,
    POSTERITY,
    ROWS,
    STAGE_3A,
    STATUS,
    CommitMove,
    Manifest,
    Posterity,
)

CAP_USD = 8.50  # requirement 34, approved at Gate 1 (2026-11-28)
CONVERGE_MODELS = tuple(PINS)
# The cells that can lead (requirement 24), as decide_screen derives them; the first slice prices converge at their mean
# per-task cost (requirement 68).
LEADING_CELLS = tuple(cell for cell in CELLS if cell not in (decision.WHOLE_SPEC, decision.POINTERS))
SLICE_PER_WORKLOAD = 5  # requirement 35: 10 tasks per cell per model, 5 W-GURU and 5 W-BIG
REPEAT_PER_WORKLOAD = 50  # requirement 27: the A/A repeat on 100 converge tasks
POSTERITY_TASKS = 50  # requirement 62: W-BIG converge tasks, drawn by the recorded seed
POSTERITY_CELLS = ("implicit", "hybrid", "retriever-tool")  # the cells that build a list (requirement 63)
# Requirement 62: the 16k budget, rank-greedy, for every size class (16k is never selectable, requirement 57).
POSTERITY_CHOICES = tuple(
    Choice(size_class=klass, budget=max(LIST_BUDGETS), rule="rank-greedy") for klass in SIZE_CLASSES
)
CAP_REASONS = ("cap", "projection over cap")


def cap_in_force(directory: Path, cap: float | None) -> float:
    """The cap a run in `directory` is under: the one given; with none given, the manifest's (a cap the user raised at an
    earlier pause stays raised, requirement 67), and on a first start CAP_USD."""
    if cap is not None:
        return cap
    manifest = directory / MANIFEST
    return Manifest.model_validate_json(manifest.read_text()).cap_usd if manifest.exists() else CAP_USD


def load_rows(path: Path) -> list[decision.GradedRow]:
    """The rows appended so far. A final line cut short by the watchdog mid-append is dropped, and the file is rewritten
    without it, so the next append starts a line of its own; the response cache rebuilds that row's reply at no cost."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    complete, _, cut = text.rpartition("\n")
    if cut:
        path.write_text(f"{complete}\n" if complete else "", encoding="utf-8")
    return [decision.GradedRow.model_validate_json(line) for line in complete.split("\n") if line]


Step = Literal[
    "preflight",
    "stage 3a",
    "first slice",
    "screen",
    "screen decision",
    "converge",
    "converge decision",
    "posterity",
    "verdict",
]
STEPS: tuple[Step, ...] = get_args(Step)
PAID_STEPS: tuple[Step, ...] = ("stage 3a", "first slice", "screen", "converge", "posterity")

PROGRESS = "progress.json"
PAUSE = "pause.json"
SCREEN_DECISION = "screen_decision.json"
CONVERGE_DECISION = "converge_decision.json"
WORKLOADS: tuple[Literal["w-guru", "w-big"], ...] = ("w-guru", "w-big")


class Arm(Frozen):
    """One configuration a stage runs: a cell in a serialisation, its replies cached under its tag (empty: the name and
    model, so no two arms share a reply). `name` names it in the cache tag: the cell in the screen; anchor, minified,
    runner-up or repeat in converge."""

    stage: decision.Stage
    name: str
    cell: str
    serialisation: Literal["unquoted", "minified"] = "unquoted"
    tag: str = ""
    is_repeat: bool = False


class RowKey(NamedTuple):
    """What identifies a graded row in its stage, so a resume skips the rows already appended."""

    stage: decision.Stage
    label: str
    model: str
    task: str
    is_repeat: bool


class Slot(NamedTuple):
    arm: Arm
    model: str
    task: TaskRow

    @property
    def key(self) -> RowKey:
        label = self.arm.cell + (decision.MINIFIED_SUFFIX if self.arm.serialisation == "minified" else "")
        return RowKey(self.arm.stage, label, self.model, self.task["id"], self.arm.is_repeat)


def key_of(row: decision.GradedRow) -> RowKey:
    return RowKey(row.stage, row.label, row.grade.model, row.grade.task, row.is_repeat)


class TaskInputs(NamedTuple):
    """What one task sends in one serialisation: the query, its specification's index, spec card and list builder."""

    query: str
    index: OperationIndex
    card: str
    build_list: Callable[[str], str]


class Progress(Frozen):
    """The steps a resume skips."""

    finished: tuple[Step, ...] = ()


class StepResult(Frozen):
    step: Step
    rows: int
    cost_usd: float
    seconds: float
    limit_seconds: float | None  # None: the stall rule only


class Projection(NamedTuple):
    cost: float
    seconds: float


@dataclass(frozen=True)
class Pieces:
    """What the run calls. `connect` builds a model's client over the run's cost log and response cache, so every paid
    call is logged with its model and provider; `check_drift` is the run-start drift check with the fill of the missing
    3-large vectors after it; `prices` are the listed prices that price a model the screen did not run; `grader` grades
    every plan; `build_manifest` is the manifest's facts the run does not own (the run sets its cap, cost and balances);
    the decision rules are `p3_agent.decision`'s, called by the run."""

    preflight: Sequence[PreflightStep]
    verify_corpus: Callable[[], Sequence[str]]
    read_balance: Callable[[], float]
    check_drift: Callable[[], None]
    run_stage_3a: Callable[[Path], None]
    connect: Callable[[str, CostLog, ResponseCache], AgentModel]
    prepare: Callable[[str, Serialisation], TaskInputs]
    prices: Mapping[str, ListedPrices]
    grader: PlanGrader
    build_manifest: Callable[[], Manifest]
    write_verdict: Callable[[Path], None]
    # Whether the second commit descends from the first; a resume at a moved commit needs it (Addendum 9).
    descends: Callable[[str, str], bool] = lambda began, now: False


class P3Run:
    """One run in `directory`, under the cap in force `cap`; `run` goes as far as it can and says where it ended. The
    directory is the one `p3_agent.verdict.read_run` reads: graded_rows.jsonl, status.json, manifest.json and
    cost_log.tsv, with the run's own progress.json, pause.json, decisions and per-step results beside them."""

    def __init__(
        self,
        directory: Path,
        task_sets: TaskSets,
        pieces: Pieces,
        cap: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        report: Callable[[str], None] = print,
        cost_log: CostLog | None = None,
        may_move_commit: bool = False,
        cache_seeds: Sequence[Path] = (),
    ) -> None:
        """`cap` is the cap in force: with none given, the manifest's cap in a directory that holds one, else CAP_USD
        (`cap_in_force`). `cost_log` is given when the pieces log into it too (the recorded run's embedder), and is then
        the directory's cost log under that cap. With `may_move_commit` a resume may run at a commit that descends from
        the one the run last ran at, and the move is recorded in the manifest (Addendum 9). `cache_seeds` are other
        caches' packs the run's response cache reads and never writes."""
        directory.mkdir(parents=True, exist_ok=True)
        cap = cap_in_force(directory, cap)
        self.directory = directory
        self.tasks = task_sets
        self.pieces = pieces
        self.cap = cap
        self.clock = clock
        self.sleep = sleep
        self.report = report
        self.cost_log = cost_log or CostLog(directory / COST_LOG, cap)
        self.may_move_commit = may_move_commit
        if (self.cost_log.path, self.cost_log.hard_cap) != (directory / COST_LOG, cap):
            raise ValueError(f"the run's cost log is {directory / COST_LOG} under USD {cap:.2f}")
        # The run directory holds its replies as response_cache.jsonl, packed when the run completes; `cache_seeds` are
        # another run's packs a follow-up replays from, read and never written (Addendum 11).
        self.cache = ResponseCache(directory, cache_seeds)
        self.models = {model: pieces.connect(model, self.cost_log, self.cache) for model in CONVERGE_MODELS}
        self.rows = load_rows(directory / ROWS)
        self.resumed: StageLimits | None = None
        self.is_checked = False
        self.step: Step = STEPS[0]
        self.progress = Progress()
        self.manifest: Manifest

    @property
    def remaining_cap(self) -> float:
        return self.cap - self.cost_log.total

    def run(self) -> decision.RunStatus:
        """RunStartFailed (a check that refuses, or a cap pause resumed under the same cap) and PreflightFailed propagate
        before any paid call; a failed free check, at a resume as at a start, is a pause."""
        steps: dict[Step, Callable[[], None]] = {
            "preflight": self.run_preflight,
            "stage 3a": lambda: self.pieces.run_stage_3a(self.directory / STAGE_3A),
            "first slice": lambda: self.run_slots(self.slice_slots(), StageLimits(clock=self.clock)),
            "screen": self.run_screen,
            "screen decision": self.decide_screen,
            "converge": self.run_converge,
            "converge decision": self.decide_converge,
            "posterity": self.run_posterity,
            "verdict": self.write_verdict,
        }
        try:
            self.start()
            for step in STEPS:
                if step in self.progress.finished:
                    continue
                self.step = step
                if step in PAID_STEPS and not self.is_checked:
                    check_run_start(
                        self.pieces.verify_corpus,
                        self.pieces.read_balance,
                        self.remaining_cap,
                        self.pieces.check_drift,
                    )
                    self.is_checked = True
                steps[step]()
                self.save_progress(Progress(finished=(*self.progress.finished, step)))
        except (RunPaused, SpendCapReached) as stop:
            return self.pause(stop)
        return decision.RunStatus(state="complete", commit=self.manifest.commit)

    def start(self) -> None:
        manifest_path, progress_path, pause_path = (
            self.directory / MANIFEST,
            self.directory / PROGRESS,
            self.directory / PAUSE,
        )
        if not manifest_path.exists():
            balance = self.pieces.read_balance()
            self.manifest = self.pieces.build_manifest().model_copy(
                update={"credit_before": balance, "credit_after": balance, "cap_usd": self.cap}
            )
            self.save_progress(self.progress)
            self.save_manifest("partial")
            return
        self.manifest = Manifest.model_validate_json(manifest_path.read_text())
        self.progress = Progress.model_validate_json(progress_path.read_text())
        moves = self.manifest.commit_moves
        began, now = moves[-1].commit if moves else self.manifest.commit, self.pieces.build_manifest().commit
        if began != now:
            if not (self.may_move_commit and self.pieces.descends(began, now)):
                raise RunStartFailed(
                    "commit",
                    f"the run in {self.directory} last ran at {began}, HEAD is {now}; it resumes at a later commit "
                    "only with --resume-across-commits, at a commit that descends from it",
                )
            move = CommitMove(commit=now, rows=len(self.rows))
            self.manifest = self.manifest.model_copy(update={"commit_moves": (*moves, move)})
            self.report(f"resumed at {now}, which descends from {began}, with {move.rows} rows made before it")
        if pause_path.exists():
            record = PauseRecord.model_validate_json(pause_path.read_text())
            if record.reason in CAP_REASONS and self.cap <= self.manifest.cap_usd:
                raise RunStartFailed(
                    "cap",
                    f"the run paused ({record.reason}) under USD {self.manifest.cap_usd:.2f}; it resumes under a raised cap",
                )
            # a check that fails inside the resume pauses the run again, in the stage it was paused in
            self.step = cast(Step, record.stage)
            self.resumed = resume_run(
                pause_path,
                self.pieces.verify_corpus,
                self.pieces.read_balance,
                self.remaining_cap,
                self.pieces.check_drift,
            )
            self.is_checked = True
        self.save_manifest("partial")

    def save_progress(self, progress: Progress) -> None:
        self.progress = progress
        (self.directory / PROGRESS).write_text(progress.model_dump_json(indent=1) + "\n")

    def save_manifest(self, status: Literal["complete", "partial"]) -> None:
        """The manifest as the verdict reads it: the cap in force, the logged spend and the balances either side."""
        self.manifest = self.manifest.model_copy(
            update={"cap_usd": self.cap, "cost_usd": self.cost_log.total, "status": status}
        )
        (self.directory / MANIFEST).write_text(self.manifest.model_dump_json(indent=2) + "\n")

    def pause(self, stop: RunPaused | SpendCapReached) -> decision.RunStatus:
        """Records the pause under the step that was running, whatever raised it, with the step's rows so far."""
        if isinstance(stop, RunPaused):
            # a pinned client's pause names its model as the stage; the run's own names the step
            paused = stop if stop.stage == self.step else RunPaused(stop.reason, self.step, str(stop))
        else:
            paused = RunPaused("cap", self.step, str(stop))
        is_slotted = self.step in ("first slice", "screen", "converge", "posterity")
        slots = self.slots(self.step) if is_slotted else []
        keys = {slot.key for slot in slots}
        done = [row for row in self.rows if key_of(row) in keys]
        record_pause(self.directory / PAUSE, paused, len(done), len(slots), sum(row.agent.seconds for row in done))
        status = decision.RunStatus(state="paused", reason=paused.reason, stage=self.step, commit=self.manifest.commit)
        self.save_manifest("partial")
        (self.directory / STATUS).write_text(status.model_dump_json(indent=1) + "\n")
        self.report(f"{paused}; logged spend USD {self.cost_log.total:.4f} of the USD {self.cap:.2f} cap")
        if is_slotted and paused.reason == "cap":
            self.report(
                f"projected USD {self.project_left():.4f} for what is left; raise the cap to resume, or end the run"
            )
        return status

    def end(self) -> decision.RunStatus:
        """The user's other choice at a pause: the run is marked stopped, keeps every row and chooses nothing (requirements
        48, 67 and 70). A drift pause can only end here; nothing is embedded or sent."""
        record = PauseRecord.model_validate_json((self.directory / PAUSE).read_text())
        self.manifest = Manifest.model_validate_json((self.directory / MANIFEST).read_text())
        self.save_manifest("partial")
        (self.directory / ROWS).touch()
        status = decision.RunStatus(
            state="stopped", reason=record.reason, stage=record.stage, commit=self.manifest.commit
        )
        (self.directory / STATUS).write_text(status.model_dump_json(indent=1) + "\n")
        self.pieces.write_verdict(self.directory)
        return status

    def project_left(self) -> float:
        """The spend of what is left from the step that paused, as the stage gates project it (requirement 68)."""
        if self.step == "posterity":
            return self.project_posterity(self.slots("posterity")).cost
        cost = self.project(self.slots(self.step)).cost
        if self.step == "first slice":
            cost += self.project(self.screen_slots()).cost + self.converge_cost()
        elif self.step == "screen":
            cost += self.converge_cost()
        return cost

    def run_preflight(self) -> None:
        times = run_preflight(self.pieces.preflight)
        (self.directory / "preflight.json").write_text(json.dumps([t.model_dump() for t in times], indent=1) + "\n")

    def pick_slice_tasks(self) -> list[TaskRow]:
        screen = self.tasks["sets"]["screen"]
        return [
            task
            for workload in WORKLOADS
            for task in [task for task in screen if task["workload"] == workload][:SLICE_PER_WORKLOAD]
        ]

    def slice_slots(self) -> list[Slot]:
        """The screen's first slice; its rows are screen rows (requirement 35: there is no separate dry-run stage)."""
        return self.cross(self.screen_arms(), decision.SCREEN_MODELS, self.pick_slice_tasks())

    def screen_slots(self) -> list[Slot]:
        """The screen past its first slice, whose rows stay the screen's."""
        first = {task["id"] for task in self.pick_slice_tasks()}
        rest = [task for task in self.tasks["sets"]["screen"] if task["id"] not in first]
        return self.cross(self.screen_arms(), decision.SCREEN_MODELS, rest)

    @staticmethod
    def screen_arms() -> list[Arm]:
        return [Arm(stage="screen", name=cell, cell=cell) for cell in CELLS]

    def converge_slots(self, lead: str, runner_up: str | None) -> list[Slot]:
        """The anchor, the lead minified, the runner-up when carried, and the anchor repeated under its own cache tag on
        50 W-GURU and 50 W-BIG converge tasks drawn by the recorded seed, so a resumed repeat reads its own replies."""
        arms = [
            Arm(stage="converge", name="anchor", cell=lead),
            Arm(stage="converge", name="minified", cell=lead, serialisation="minified"),
            *([Arm(stage="converge", name="runner-up", cell=runner_up)] if runner_up else []),
        ]
        converge = self.tasks["sets"]["converge"]
        draw = random.Random(f"{self.tasks['seed']}:repeat")
        repeat = [
            task
            for workload in WORKLOADS
            for pool in [[task for task in converge if task["workload"] == workload]]
            for task in draw.sample(pool, min(REPEAT_PER_WORKLOAD, len(pool)))
        ]
        repeat_arm = Arm(stage="converge", name="repeat", cell=lead, tag=REPEAT_TAG, is_repeat=True)
        return [*self.cross(arms, CONVERGE_MODELS, converge), *self.cross([repeat_arm], CONVERGE_MODELS, repeat)]

    @staticmethod
    def cross(arms: Sequence[Arm], models: Sequence[str], tasks: Sequence[TaskRow]) -> list[Slot]:
        """Task by task, so a pause mid-step leaves every arm and model with about the same share of rows."""
        return [Slot(arm, model, task) for task in tasks for model in models for arm in arms]

    def slots(self, step: Step) -> list[Slot]:
        if step == "first slice":
            return self.slice_slots()
        if step == "screen":
            return self.screen_slots()
        if step == "posterity":
            return self.posterity_slots(self.read_converge_decision().default)
        screen = self.read_screen_decision()
        return self.converge_slots(screen.lead, screen.runner_up)

    def posterity_slots(self, default: str) -> list[Slot]:
        """The default configuration, in its own serialisation, on DeepSeek alone, on 50 W-BIG converge tasks drawn by the
        recorded seed (requirement 62)."""
        is_minified = default.endswith(decision.MINIFIED_SUFFIX)
        arm = Arm(
            stage="posterity",
            name="posterity",
            cell=default.removesuffix(decision.MINIFIED_SUFFIX),
            serialisation="minified" if is_minified else "unquoted",
        )
        pool = [task for task in self.tasks["sets"]["converge"] if task["workload"] == "w-big"]
        draw = random.Random(f"{self.tasks['seed']}:posterity")
        return self.cross([arm], [decision.DEEPSEEK], draw.sample(pool, min(POSTERITY_TASKS, len(pool))))

    def read_converge_decision(self) -> decision.ConvergeDecision:
        return TypeAdapter(decision.ConvergeDecision).validate_json((self.directory / CONVERGE_DECISION).read_text())

    def read_screen_decision(self) -> decision.ScreenDecision:
        return TypeAdapter(decision.ScreenDecision).validate_json((self.directory / SCREEN_DECISION).read_text())

    def run_slots(self, slots: Sequence[Slot], limits: StageLimits) -> None:
        """Runs every slot not yet in the rows, grading each plan and appending the row as it arrives; the step's results
        when it ends. A cell that cannot run on a specification made no call and has no row."""
        done = {key_of(row) for row in self.rows}
        with limits:
            for slot in slots:
                if slot.key in done:
                    continue
                self.cost_log.check()
                inputs = self.pieces.prepare(slot.task["id"], slot.arm.serialisation)
                build_list = inputs.build_list
                if slot.arm.stage == "posterity" and isinstance(build_list, SizeClassList):
                    build_list = SizeClassList(
                        build_list.graph,
                        POSTERITY_CHOICES,
                        build_list.rank,
                        build_list.serialisation,
                        build_list.renders,
                    )
                agent = run_agent_task(
                    self.models[slot.model],
                    slot.model,
                    slot.arm.cell,
                    slot.task["id"],
                    inputs.query,
                    index=inputs.index,
                    card=inputs.card,
                    build_list=build_list,
                    tag=slot.arm.tag or f"{slot.arm.name}:{slot.model}",
                )
                if agent.outcome != "n/a":
                    outcome = AgentOutcome(agent.cell, agent.model, agent.task, len(agent.calls), agent.plan)
                    row = decision.GradedRow(
                        agent=agent,
                        grade=self.pieces.grader.grade(outcome),
                        stage=slot.arm.stage,
                        serialisation=slot.arm.serialisation,
                        workload=cast(Literal["w-guru", "w-big"], slot.task["workload"]),
                        style=cast(Literal["llm", "human"], slot.task["style"]),
                        is_repeat=slot.arm.is_repeat,
                    )
                    with (self.directory / ROWS).open("a", encoding="utf-8") as rows:
                        rows.write(row.model_dump_json() + "\n")
                    self.rows.append(row)
                limits.progress(self.step)
        keys = {slot.key for slot in slots}
        written = [row for row in self.rows if key_of(row) in keys]
        result = StepResult(
            step=self.step,
            rows=len(written),
            cost_usd=sum(row.agent.cost for row in written),
            seconds=sum(row.agent.seconds for row in written),
            limit_seconds=None if limits.limit_seconds == float("inf") else limits.limit_seconds,
        )
        steps = self.directory / "stages"
        steps.mkdir(exist_ok=True)
        (steps / f"{self.step.replace(' ', '_')}.json").write_text(result.model_dump_json(indent=1) + "\n")

    def screen_rows(self, cells: Collection[str]) -> list[AgentRow]:
        return [row.agent for row in self.rows if row.stage == "screen" and row.agent.cell in cells]

    def price(self, cells: Collection[str], model: str) -> Projection:
        """One task's cost and seconds, from the measured screen rows of `cells` on `model`. A model the screen did not
        run is priced by the rows' mean tokens at its listed prices, its seconds the rows' mean on the screen models. A
        cell with no measured row (it cannot run on any specification) costs nothing."""
        rows = self.screen_rows(cells)
        if not rows:
            return Projection(0.0, 0.0)
        own = [row for row in rows if row.model == model]
        if own:
            return Projection(fmean(row.cost for row in own), fmean(row.seconds for row in own))
        listed = self.pieces.prices[model]
        cost = fmean(row.prompt_tokens for row in rows) * listed.prompt
        cost += fmean(row.output_tokens for row in rows) * listed.completion
        return Projection(cost, fmean(row.seconds for row in rows))

    def project(self, slots: Sequence[Slot], priced_as: Collection[str] = (), surcharge: float = 0.0) -> Projection:
        """The slots not yet run, each priced as its cell or, with `priced_as`, as the mean of those cells, plus
        `surcharge` a slot."""
        done = {key_of(row) for row in self.rows}
        prices = [self.price(priced_as or {slot.arm.cell}, slot.model) for slot in slots if slot.key not in done]
        return Projection(sum(p.cost + surcharge for p in prices), sum(p.seconds for p in prices))

    def project_posterity(self, slots: Sequence[Slot]) -> Projection:
        """The screen's price of the cell plus the 16k list's prompt tokens at DeepSeek's listed price on every turn the
        list is sent: each LLM call of the agent loop, as many as the cell's measured screen rows made on average, at
        most the tool-call limit's turns and the closing reply (requirement 62). A cell with no measured row is priced at
        that most."""
        per_turn = max(LIST_BUDGETS) * self.pieces.prices[decision.DEEPSEEK].prompt
        rows = self.screen_rows({slot.arm.cell for slot in slots})
        most = TOOL_CALL_LIMIT + 1
        turns = min(most, fmean(row.llm_calls for row in rows)) if rows else most
        return self.project(slots, surcharge=per_turn * turns)

    def converge_cost(self) -> float:
        """Converge without the runner-up, which may never run, the lead not yet known: every slot is priced as the mean
        of the cells that can lead."""
        return self.project(self.converge_slots(LEADING_CELLS[0], None), priced_as=LEADING_CELLS).cost

    def gate(self, spend: float, step_seconds: float) -> StageLimits:
        """Pauses when the projected spend is over the remaining cap; otherwise the step's limits: the resumed step's
        own when its pause re-projected them from its pace, else its projected seconds x 1.25 (requirements 35 to 37)."""
        self.report(
            f"{self.step}: projected USD {spend:.4f} for what remains, {step_seconds:.0f} s for this step; "
            f"remaining cap USD {self.remaining_cap:.4f}"
        )
        if spend > self.remaining_cap:
            detail = f"USD {spend:.4f} projected, USD {self.remaining_cap:.4f} of the cap remains"
            raise RunPaused("projection over cap", self.step, detail)
        resumed = self.resumed
        if resumed is not None and resumed.stage == self.step and resumed.limit_seconds != float("inf"):
            return StageLimits(resumed.limit_seconds, clock=self.clock)
        return StageLimits(wall_clock_limit(step_seconds), clock=self.clock)

    def run_screen(self) -> None:
        """The screen past its first slice. Its projection adds converge without the runner-up, which may never run, the
        lead not yet known: every converge slot is priced as the mean of the cells that can lead (requirement 68)."""
        rest = self.project(self.screen_slots())
        self.run_slots(self.screen_slots(), self.gate(rest.cost + self.converge_cost(), rest.seconds))

    def decide_screen(self) -> None:
        chosen = decision.decide_screen(self.rows)
        (self.directory / SCREEN_DECISION).write_bytes(TypeAdapter(decision.ScreenDecision).dump_json(chosen, indent=1))

    def run_converge(self) -> None:
        """Re-projected from the screen's rows at the actual lead, the runner-up included when carried."""
        slots = self.slots("converge")
        projected = self.project(slots)
        self.run_slots(slots, self.gate(projected.cost, projected.seconds))

    def decide_converge(self) -> None:
        chosen = decision.decide_converge(self.rows, self.read_screen_decision())
        (self.directory / CONVERGE_DECISION).write_bytes(
            TypeAdapter(decision.ConvergeDecision).dump_json(chosen, indent=1)
        )

    def run_posterity(self) -> None:
        """Requirements 62, 63 and 65. Over the remaining cap the stage is skipped, or cut short when it already holds
        rows; at the cap or a stage limit (wall clock or stall) it stops and keeps its rows, recorded as cut short, and
        the run finishes with converge's choice. A provider outage or an off-pin reply pauses the run as in every stage,
        resumable from the response cache."""
        default = self.read_converge_decision().default
        path = self.directory / POSTERITY

        def record(state: Literal["run", "not applicable", "skipped", "cut short"], detail: str = "") -> None:
            path.write_text(Posterity(state=state, label=default, detail=detail).model_dump_json(indent=1) + "\n")

        if default.removesuffix(decision.MINIFIED_SUFFIX) not in POSTERITY_CELLS:
            record("not applicable", f"{default} builds no list")
            return
        slots = self.slots("posterity")
        keys = {slot.key for slot in slots}
        projected = self.project_posterity(slots)
        cost = projected.cost
        if cost > self.remaining_cap:
            over = f"USD {cost:.4f} projected, USD {self.remaining_cap:.4f} of the cap remains"
            # a resume after an outage inside the stage holds the rows paid before it: the stage ran, and stops here
            kept = sum(key_of(row) in keys for row in self.rows)
            if kept:
                record("cut short", f"{kept} of {len(slots)} rows kept; {over}")
                self.report(f"posterity cut short at {kept} of {len(slots)} rows: {over}")
                return
            record("skipped", over)
            self.report(f"posterity skipped: {over}")
            return
        record("run")
        try:
            self.run_slots(slots, self.gate(cost, projected.seconds))
        except (RunPaused, SpendCapReached) as stop:
            if isinstance(stop, RunPaused) and stop.reason not in ("wall clock", "stall"):
                raise
            kept = sum(key_of(row) in keys for row in self.rows)
            record("cut short", f"{kept} of {len(slots)} rows kept; {stop}")
            self.report(f"posterity cut short at {kept} of {len(slots)} rows: {stop}")

    def write_verdict(self) -> None:
        """The balance after billing settles goes into the manifest beside the one read before the run, with the run
        complete, for the verdict."""
        settled = wait_for_settlement(self.pieces.read_balance, read_last_paid_at(self.cost_log.path), sleep=self.sleep)
        if not settled.has_settled:
            self.report(f"the balance had not settled when read: USD {settled.balance:.4f}")
        self.manifest = self.manifest.model_copy(update={"credit_after": settled.balance})
        self.save_manifest("complete")
        status = decision.RunStatus(state="complete", commit=self.manifest.commit)
        (self.directory / STATUS).write_text(status.model_dump_json(indent=1) + "\n")
        self.cache.pack()
        self.pieces.write_verdict(self.directory)
