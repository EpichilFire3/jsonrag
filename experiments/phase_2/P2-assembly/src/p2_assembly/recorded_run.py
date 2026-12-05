"""The recorded P2 run, end to end (the P2-assembly spec, Technical constraints, requirements 36 to 40, 45 and 64): the
stages the earlier tickets built, run in the spec's order from one command, under one cost log and its USD 4.00 cap,
with everything written in the results directory.

    python -m p2_assembly.recorded_run [--stop-after-2a]
    python -m p2_assembly.recorded_run --reuse-stage-2a
    python -m p2_assembly.recorded_run --verify
    python -m p2_assembly.recorded_run --rehearse <loopback base URL> --scratch <directory> [--documents NAME ...]

A recorded run starts from a clean tree at a commit reachable from the integration branch and refuses otherwise, before
the key is read. The key is read into this process only and the balance before the first paid call; under USD 4.00
the run is refused. The stages are the preflight, stage 2a, the dry run, the bridge check, stage 2b, the decision
rule with the convergence cell, and the verdict. Each writes its results when it ends and `recorded_run.json` names the
stages finished, so the same command after a pause, a crash or `--stop-after-2a` continues from the first unfinished
stage; the stages' own records and response caches mean no finished stage repeats and no cached call is sent again.
A stop the spec leaves to the user ends the run with its stage and reason in `manifest.json` as it happens, status
stopped, no default chosen and a non-zero exit, and the same command refuses to rerun it: the user decides. A pause is
the same with status partial (run state paused), and rerunning the same command resumes it. `manifest.json` is this
member's Manifest contract: the RunManifest P1's recorded run writes, with the facts of this run beside it. Once it is
written, a run that made paid calls waits for billing to settle and rewrites it with the closing balance.

A recorded run writes only in the results directory. A rehearsal runs the same path against a loopback stub, in a scratch
directory (which a recorded run never resumes, nor a rehearsal a recorded run's), with no key read, no check of the tree
and every off-machine connection refused. `--documents` limits stage 2a's documents and is a rehearsal's only.

`--reuse-stage-2a` starts a new recorded run from the dry run, on the preflight record, the ceiling record and the stage
2a tables already committed in the results directory by a stopped run (Addendum 13): stage 2a is not run again."""

import argparse
import json
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path
from typing import Literal, NamedTuple
from urllib.parse import urlsplit

from pydantic import TypeAdapter

from jsonrag.contracts import Frozen
from jsonrag.remote import ProviderError
from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.pinned import PINS, RunPaused
from jsonrag_eval.runs import (
    INTEGRATION_BRANCH,
    RunEnd,
    RunPermit,
    RunRefused,
    build_manifest,
    check_recordable,
    read_contract_versions,
    write_manifest,
)
from jsonrag_eval.spend import CostLog
from p1_retrieval.run import CORPUS, find_main_checkout, read_key
from p2_assembly.bridge_check import run_bridge_check
from p2_assembly.ceiling import current_commit
from p2_assembly.contracts import CONTRACTS, Manifest, Served
from p2_assembly.decision import Decision, DecisionInputError
from p2_assembly.decision_run import decide_from_records, decide_run
from p2_assembly.dry_run import SPEND_CAP_USD, Inventory, build_inventory, list_convergence_candidates, run_dry_run
from p2_assembly.gates import Endpoint, GateStopped
from p2_assembly.operation_rows import OPERATION_ROWS, read_operation_rows
from p2_assembly.phase_0 import Phase0, load_phase_0
from p2_assembly.plan_2b import Cell, HarnessBugError, read_plan, read_plan_names
from p2_assembly.preflight import (
    PREFLIGHT,
    OffMachineRequest,
    PreflightFailed,
    is_loopback,
    refuse_hub_downloads,
    refuse_off_machine,
    run_preflight,
)
from p2_assembly.prompts import TaskPrompts, render_task_texts
from p2_assembly.stage_2a import TokenizerCounter, run_stage_2a, write_result
from p2_assembly.stage_2b import (
    CONVERGENCE_STAGE,
    MAXIMUM_MINUTES,
    MeasuredRow,
    read_rows,
    read_status,
    run_stage_2b,
)
from p2_assembly.stage_2b import RunRefused as StageRefused
from p2_assembly.stage_limits import STAGE_2A_MAXIMUM_MINUTES
from p2_assembly.verdict import write_verdict

CARD = Path(__file__).parents[2]
REPO = CARD.parents[2]
KEYS = Path("~/.config/jsonrag/keys.env")
KEY_NAME = "OPENROUTER_API_KEY"
RESULTS = CARD / "results"
PLAN = CARD / "plan_2b.json"

MANIFEST = "manifest.json"
STATE = "recorded_run.json"
DECISION = "decision.json"
COSTS = "costs.tsv"
CEILING = "stage_2a_ceiling.json"
STAGE_2A = "stage_2a"

MIN_BALANCE_USD = SPEND_CAP_USD  # the cap is the floor (requirement 92)
SETTLE_AFTER_SECONDS = 10 * 60  # no read of the closing balance sooner than this after the last paid call
SETTLE_EVERY_SECONDS = 2 * 60
SETTLE_AT_MOST_SECONDS = 60 * 60

STAGES = ("preflight", "stage 2a", "dry run", "bridge check", "stage 2b", "decision", "verdict")
THROUGH_2A = STAGES[:2]


class Stopped(Exception):
    """A stop the spec leaves to the user: the stage and why."""

    def __init__(self, stage: str, reason: str) -> None:
        super().__init__(f"stopped at {stage}: {reason}")
        self.stage = stage
        self.reason = reason


class Paused(Stopped):
    """A pinned provider that did not answer: the run resumes from the response cache when it is rerun."""


class State(Frozen):
    """What a rerun needs of the run so far: where it started, what the balance was before its first paid call and which
    stages ended."""

    commit: str
    balance_before: float
    finished: tuple[str, ...]
    is_rehearsal: bool = False
    stage_2a_commit: str | None = None  # the commit an earlier run measured the reused stage 2a at (Addendum 13)


class Options(NamedTuple):
    directory: Path
    base_url: str | None = None  # a loopback stub: a rehearsal
    documents: tuple[str, ...] | None = None
    is_stopping_after_2a: bool = False
    is_estimating: bool = True
    is_reusing_2a: bool = False

    @property
    def is_rehearsal(self) -> bool:
        return self.base_url is not None


class Settlement(NamedTuple):
    balance: float
    read_at: str
    has_settled: bool


def wait_for_settlement(
    read: Callable[[], float],
    last_paid_at: float | None,
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
) -> Settlement:
    """The closing balance once billing has settled: no read until 10 minutes after the last paid call, then one every 2
    minutes until two reads agree, for at most 60 minutes. With no paid call (or a rehearsal's none), one read."""
    if last_paid_at is not None:
        sleep(max(0.0, last_paid_at + SETTLE_AFTER_SECONDS - clock()))
    first = clock()
    balance = read()
    read_at = datetime.now(UTC).isoformat(timespec="seconds")
    if last_paid_at is None:
        return Settlement(balance, read_at, True)
    while clock() - first < SETTLE_AT_MOST_SECONDS:
        sleep(SETTLE_EVERY_SECONDS)
        latest = read()
        read_at = datetime.now(UTC).isoformat(timespec="seconds")
        if latest == balance:
            return Settlement(latest, read_at, True)
        balance = latest
    return Settlement(balance, read_at, False)


def read_last_paid_at(cost_log: Path) -> float | None:
    """When the cost log's last row was written, as epoch seconds; None for a log with no row."""
    rows = cost_log.read_text().splitlines()[1:]
    return time.mktime(time.strptime(rows[-1].split("\t")[0], "%Y-%m-%dT%H:%M:%S")) if rows else None


def count_served(directory: Path) -> list[Served]:
    counts = Counter((row.model, row.provider) for row in read_rows(directory))
    return [
        Served(model=m, pinned_provider=PINS[m].provider, provider=p, rows=n) for (m, p), n in sorted(counts.items())
    ]


def describe_served(served: Sequence[Served]) -> list[str]:
    """The VERDICT.md section that reports which provider served the rows, and how many differ from their pin."""
    mismatched = sum(s.rows for s in served if s.provider != s.pinned_provider)
    return [
        "",
        "## Providers",
        "",
        "Stage 2b rows by the model and provider that served them.",
        "",
        "| model | pinned provider | served by | rows |",
        "|---|---|---|---|",
        *(f"| {s.model} | {s.pinned_provider} | {s.provider} | {s.rows} |" for s in served),
        "",
        f"Rows served by another provider than their pin: {mismatched}.",
    ]


def describe_truncated(rows: Sequence[MeasuredRow]) -> list[str]:
    """The VERDICT.md section that reports the replies cut off at max_tokens (finish reason length), by task and model:
    each is scored as it arrived (requirement 35), and guru-09-04 is the task known to reach it (Addendum 13)."""
    counts = Counter((row.task, row.model) for row in rows if row.finish_reason == "length")
    return [
        "",
        "## Truncated replies",
        "",
        "Stage 2b rows whose reply stopped at max_tokens (1,024), by task and model. They are scored as they arrived.",
        "",
        "| task | model | rows |",
        "|---|---|---|",
        *(f"| {task} | {model} | {n} |" for (task, model), n in sorted(counts.items())),
        "",
        f"Truncated rows: {sum(counts.values())} of {len(rows)}.",
    ]


def describe_reused(commit: str | None) -> list[str]:
    """The VERDICT.md line that names where stage 2a's tables come from when the run reused them."""
    if commit is None:
        return []
    return [
        "",
        "## Stage 2a",
        "",
        f"Stage 2a was not run again: its tables are the ones a stopped run measured at {commit}, reused under Addendum 13.",
    ]


def read_reusable_2a(directory: Path) -> str:
    """The commit the committed stage 2a was measured at; RunRefused when the directory does not hold a complete one."""
    status = directory / STAGE_2A / "stage_2a_status.tsv"
    needed = (directory / PREFLIGHT, directory / CEILING, directory / STAGE_2A / OPERATION_ROWS, status)
    missing = [path.name for path in needed if not path.is_file()]
    if missing:
        raise RunRefused(f"run refused: no stage 2a to reuse in {directory}; missing {', '.join(missing)}")
    if not status.read_text().splitlines()[1].startswith("complete"):
        raise RunRefused(f"run refused: the stage 2a in {directory} did not complete")
    return str(json.loads((directory / CEILING).read_text())["commit"])


def read_state(directory: Path) -> State | None:
    path = directory / STATE
    return State.model_validate_json(path.read_text()) if path.is_file() else None


class RecordedRun:
    """One run of the card in `options.directory`: its endpoint, its cost log and the stages."""

    def __init__(
        self, options: Options, report: Callable[[str], None], state: State, endpoint: Endpoint, cost_log: CostLog
    ) -> None:
        self.options = options
        self.directory = options.directory
        self.report = report
        self.state = state
        self.endpoint = endpoint
        self.cost_log = cost_log
        self.corpus = find_main_checkout() / CORPUS
        self.plan = read_plan(PLAN)
        self.ceiling = self.directory / CEILING
        self.stage_2a = self.directory / STAGE_2A
        self.phase_0: Phase0 = load_phase_0(self.corpus)
        self.counter = TokenizerCounter()

    @cached_property
    def inventory(self) -> Inventory:
        """Every call the run may send, rendered once for the stages that need it."""
        cells = [*self.plan.cells, *list_convergence_candidates(self.plan)]
        texts = render_task_texts(self.corpus, (*self.plan.request_tasks, *self.plan.factual_tasks), cells)
        return build_inventory(self.plan, TaskPrompts(self.corpus, self.phase_0), texts, self.phase_0)

    def run_stages(self) -> None:
        """Runs each stage not yet finished, in order; Stopped or Paused ends the run."""
        stages: dict[str, Callable[[], None]] = {
            "preflight": self.run_preflight,
            "stage 2a": self.run_stage_2a,
            "dry run": self.run_dry_run,
            "bridge check": self.run_bridge_check,
            "stage 2b": self.run_stage_2b,
            "decision": self.run_decision,
            "verdict": self.run_verdict,
        }
        for name in STAGES:
            if self.options.is_stopping_after_2a and name not in THROUGH_2A:
                self.report("stopped after stage 2a as asked; nothing else has run")
                return
            if name in self.state.finished:
                continue
            stages[name]()
            self.state = self.state.model_copy(update={"finished": (*self.state.finished, name)})
            (self.directory / STATE).write_text(self.state.model_dump_json(indent=1) + "\n")

    def run_preflight(self) -> None:
        try:
            run_preflight(
                PLAN,
                self.directory,
                self.ceiling,
                self.corpus,
                self.options.documents,
                self.report,
                is_estimating=self.options.is_estimating,
            )
        except (PreflightFailed, OffMachineRequest) as failed:
            raise Stopped("preflight", str(failed)) from failed

    def run_stage_2a(self) -> None:
        result = run_stage_2a(
            self.options.documents,
            root=self.corpus,
            ceiling=self.ceiling,
            plan=read_plan_names(PLAN),
            report=self.report,
        )
        write_result(result, self.stage_2a)
        if result.stop:
            raise Stopped("stage 2a", result.stop)
        if result.status != "complete":
            raise Stopped("stage 2a", f"{result.status} while running {result.stage}")

    def pass_gate(self, stage: str, send: Callable[[], object]) -> None:
        try:
            send()
        except GateStopped as stopped:
            raise Stopped(stage, str(stopped)) from stopped
        except RunPaused as paused:
            raise Paused(stage, str(paused)) from paused

    def read_inventory(self, stage: str) -> Inventory:
        """The inventory, a render ratio defect (requirement 80) being a stop of `stage`, the stage that is running."""
        try:
            return self.inventory
        except HarnessBugError as bug:
            raise Stopped(stage, str(bug)) from bug

    def run_dry_run(self) -> None:
        self.pass_gate(
            "dry run",
            lambda: run_dry_run(
                self.endpoint, self.plan, self.read_inventory("dry run"), self.counter, self.cost_log, self.directory
            ),
        )

    def run_bridge_check(self) -> None:
        self.pass_gate("bridge check", lambda: run_bridge_check(self.endpoint, self.phase_0, self.directory))

    def check_status(self, stage: str) -> None:
        """Stops or pauses `stage` on the stage 2b status the run directory records, with the status's reason and its
        own stage (the six-cell stage or the convergence cell), so a stop records the same stage whether it happens in
        the run or is refused on a rerun."""
        status = read_status(self.directory)
        if status is not None and status.state == "stopped":
            raise Stopped(stage, f"{status.reason} ({status.stage})")
        if status is not None and status.state == "paused":
            raise Paused(stage, f"{status.reason} ({status.stage})")

    def run_stage_2b(self) -> None:
        """Sends the six-cell stage, or resumes it. A status that is the convergence cell's is the decision's to resume:
        stage 2b rerun over it would write the six-cell stage's complete over the pause."""
        status = read_status(self.directory)
        if status is None or (status.state != "complete" and status.stage != CONVERGENCE_STAGE):
            try:
                run_stage_2b(
                    self.endpoint,
                    self.plan,
                    self.read_inventory("stage 2b"),
                    self.directory,
                    self.cost_log,
                    report=self.report,
                )
            except StageRefused as refused:
                raise Stopped("stage 2b", str(refused)) from refused
        self.check_status("stage 2b")

    def run_decision(self) -> None:
        rows = read_operation_rows(self.stage_2a / OPERATION_ROWS)
        try:
            decision = decide_run(
                self.endpoint,
                self.plan,
                self.read_inventory("decision"),
                self.directory,
                self.cost_log,
                self.phase_0,
                rows,
                print_progress=self.report,
            )
        except DecisionInputError as defect:
            raise Stopped("decision", str(defect)) from defect
        self.check_status("decision")
        (self.directory / DECISION).write_text(json.dumps(asdict(decision), indent=1) + "\n")

    def run_verdict(self) -> None:
        verdict = write_verdict(self.directory, PLAN, self.stage_2a, self.ceiling, self.corpus)
        sections = [
            *describe_served(count_served(self.directory)),
            *describe_truncated(read_rows(self.directory)),
            *describe_reused(self.state.stage_2a_commit),
        ]
        verdict.write_text(verdict.read_text() + "\n".join(sections) + "\n")
        self.report(f"wrote {verdict}")


def verify(directory: Path, plan: Path, report: Callable[[str], None]) -> bool:
    """Reruns the decision rule on the recorded tables and reports, per contrast, the default and any second
    configuration, whether the rerun reproduces the recorded outcome. True when every one does."""
    recorded = TypeAdapter(Decision).validate_json((directory / DECISION).read_text())
    rows = directory / STAGE_2A / OPERATION_ROWS
    again = decide_from_records(directory, plan, rows, load_phase_0(find_main_checkout() / CORPUS))
    results = [
        (f"contrast {before.model} {before.metric} {before.cell.label}: {before.outcome}", before == after)
        for before, after in zip(recorded.contrasts, again.contrasts, strict=False)
    ]
    results.append((f"contrasts: {len(recorded.contrasts)} recorded", len(recorded.contrasts) == len(again.contrasts)))
    for name in ("default", "second"):
        cell: Cell | None = getattr(recorded, name)
        results.append((f"{name}: {'none' if cell is None else cell.label}", cell == getattr(again, name)))
    for line, is_same in results:
        report(f"{line}: {'reproduced' if is_same else 'DIFFERS'}")
    return all(is_same for _, is_same in results)


def end_run(
    run: RecordedRun, status: Literal["complete", "stopped", "partial"], stage: str, reason: str, is_checked: bool
) -> Manifest:
    """Writes the manifest through the contract's builder and writer when the run ends, the closing balance estimated,
    so that a process killed while billing settles still leaves a stop on disk for start to refuse. Then, unless the
    run paused (its settled read comes when the resumed run completes), rewrites it with the settled closing balance."""
    cost = run.cost_log.total
    before = run.state.balance_before
    served = count_served(run.directory)
    end = RunEnd(
        config=PLAN.read_text(),
        model_revisions={model: pin.provider for model, pin in PINS.items()},
        cost_usd=cost,
        credit_before=before,
        credit_after=before - cost,
        diagnostics=(),
        tables={},
        stopped=status == "stopped",
    )
    permit = RunPermit(commit=run.state.commit, schema_versions=read_contract_versions(CONTRACTS))
    manifest = Manifest(
        **build_manifest(REPO, end, permit).model_dump(exclude={"schema_version", "status"}),
        status=status,
        run_state="paused" if status == "partial" else status,
        is_rehearsal=run.options.is_rehearsal,
        was_clean=True if is_checked else None,
        is_reachable=True if is_checked else None,
        integration_branch=INTEGRATION_BRANCH,
        stage=stage,
        reason=reason,
        cap_usd=SPEND_CAP_USD,
        stage_2a_maximum_minutes=STAGE_2A_MAXIMUM_MINUTES,
        balance_after_estimated=True,
        balance_read_at=None,
        has_settled=False,
        balance_gap_usd=None,
        served=served,
        mismatched_rows=sum(s.rows for s in served if s.provider != s.pinned_provider),
        stage_2b_maximum_minutes=MAXIMUM_MINUTES,
    )
    write_manifest(run.directory, manifest)
    if status == "partial":
        return manifest
    endpoint = run.endpoint
    last_paid = None if run.options.is_rehearsal else read_last_paid_at(run.cost_log.path)
    try:
        after = wait_for_settlement(lambda: endpoint.factory.credit(endpoint.api_key, endpoint.base_url), last_paid)
    except ProviderError as failed:
        unread = f"{reason}; the closing balance could not be read: {failed}".lstrip("; ")
        manifest = manifest.model_copy(update={"reason": unread})
    else:
        manifest = manifest.model_copy(
            update={
                "credit_after": after.balance,
                "balance_after_estimated": False,
                "balance_read_at": after.read_at,
                "has_settled": after.has_settled,
                "balance_gap_usd": before - after.balance - cost,
            }
        )
    write_manifest(run.directory, manifest)
    return manifest


def read_stopped(directory: Path) -> str | None:
    """Where a run the user is to decide on stopped, from its manifest; None for a run that is not stopped."""
    path = directory / MANIFEST
    if not path.is_file():
        return None
    manifest = Manifest.model_validate_json(path.read_text())
    return f"stopped at {manifest.stage}: {manifest.reason}" if manifest.status == "stopped" else None


def start(options: Options, report: Callable[[str], None]) -> tuple[RecordedRun, bool]:
    """The run, ready to run its stages, and whether the tree was checked. A recorded run is refused, before the key is
    read, on a tree not clean at a commit reachable from the integration branch, and on a balance under USD 4.00;
    a resumed one on a commit other than the one it began at."""
    directory = options.directory
    state = read_state(directory)
    if state and state.is_rehearsal != options.is_rehearsal:
        kind = "a rehearsal" if state.is_rehearsal else "a recorded run"
        raise RunRefused(f"run refused: the run in {directory} is {kind}, and is not resumed as the other kind")
    if state and (stopped := read_stopped(directory)):
        raise RunRefused(f"run refused: the run in {directory} is {stopped}; it does not resume until the user decides")
    is_inside = directory.resolve().is_relative_to(REPO.resolve())
    permit = (
        None
        if options.is_rehearsal
        else check_recordable(REPO, CONTRACTS, outputs=directory if state and is_inside else None)
    )
    if permit and not is_inside:
        raise RunRefused(
            f"recorded run refused: {directory} is outside the repository; a recorded run writes in results/"
        )
    commit = permit.commit if permit else current_commit()
    if state and state.commit != commit:
        raise RunRefused(f"recorded run refused: the run in {directory} began at {state.commit}, HEAD is {commit}")
    key = "rehearsal" if options.is_rehearsal else read_key(KEYS.expanduser(), KEY_NAME)
    if state is None:
        # Read before anything is written, so that a refusal leaves the tree as it found it: the factory needs a cost
        # log, which here is a throwaway.
        with tempfile.TemporaryDirectory() as scratch:
            balance = ClientFactory("w-guru", CostLog(Path(scratch) / COSTS, SPEND_CAP_USD)).credit(
                key, options.base_url
            )
        if balance < MIN_BALANCE_USD:
            raise RunRefused(f"recorded run refused: the balance is USD {balance:.2f}, under USD {MIN_BALANCE_USD:.2f}")
        directory.mkdir(parents=True, exist_ok=True)
        reused = read_reusable_2a(directory) if options.is_reusing_2a else None
        state = State(
            commit=commit,
            balance_before=balance,
            finished=THROUGH_2A if reused else (),
            is_rehearsal=options.is_rehearsal,
            stage_2a_commit=reused,
        )
        if reused:
            report(f"stage 2a reused from the run at {reused}; the run starts at the dry run")
        (directory / STATE).write_text(state.model_dump_json(indent=1) + "\n")
    cost_log = CostLog(directory / COSTS, SPEND_CAP_USD)
    endpoint = Endpoint(ClientFactory("w-guru", cost_log), key, options.base_url)
    return RecordedRun(options, report, state, endpoint, cost_log), permit is not None


def run_recorded(options: Options, report: Callable[[str], None]) -> Manifest | None:
    """Runs the card as far as it goes; the manifest it ends with, None for a run ended after stage 2a as asked."""
    run, is_checked = start(options, report)
    try:
        run.run_stages()
    except Paused as paused:
        return end_run(run, "partial", paused.stage, paused.reason, is_checked)
    except Stopped as stopped:
        return end_run(run, "stopped", stopped.stage, stopped.reason, is_checked)
    if options.is_stopping_after_2a:
        return None
    return end_run(run, "complete", "verdict", "", is_checked)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m p2_assembly.recorded_run", description="The recorded P2 run.")
    parser.add_argument("--stop-after-2a", action="store_true", help="end the run after the preflight and stage 2a")
    parser.add_argument("--verify", action="store_true", help="rerun the decision rule on the recorded tables")
    parser.add_argument("--rehearse", metavar="BASE_URL", help="a rehearsal against a loopback stub at this URL")
    parser.add_argument("--scratch", type=Path, help="the rehearsal's (or the verified run's) directory")
    parser.add_argument("--documents", nargs="+", help="stage 2a's documents in a rehearsal")
    parser.add_argument(
        "--reuse-stage-2a",
        action="store_true",
        help="start a new run at the dry run, on the stage 2a tables committed in results/ (Addendum 13)",
    )
    parser.add_argument(
        "--no-estimator", action="store_true", help="skip the stage 2a estimator; stage 2a runs under its fixed bound"
    )
    arguments = parser.parse_args(argv)
    if arguments.rehearse and not arguments.scratch:
        parser.error("--rehearse needs --scratch")
    if arguments.scratch and not (arguments.rehearse or arguments.verify):
        parser.error("--scratch is a rehearsal's or the verify option's; a recorded run writes in results/")
    if arguments.documents and not arguments.rehearse:
        parser.error("--documents is a rehearsal's option")
    if arguments.rehearse and not is_loopback(urlsplit(arguments.rehearse).hostname):
        parser.error("--rehearse needs a loopback URL")

    def report(line: str) -> None:
        print(line, flush=True)

    directory = arguments.scratch or RESULTS
    if arguments.verify:
        if not verify(directory, PLAN, report):
            raise SystemExit("the rerun differs from the recorded outcome")
        return
    options = Options(
        directory,
        arguments.rehearse,
        tuple(arguments.documents or ()) or None,
        arguments.stop_after_2a,
        not arguments.no_estimator,
        arguments.reuse_stage_2a,
    )
    try:
        if options.is_rehearsal:
            with refuse_hub_downloads(), refuse_off_machine():
                manifest = run_recorded(options, report)
        else:
            manifest = run_recorded(options, report)
    except RunRefused as refused:
        raise SystemExit(str(refused)) from refused
    if manifest and manifest.status != "complete":
        raise SystemExit(f"{manifest.status} at {manifest.stage}: {manifest.reason}")
    if manifest:
        report(f"complete; logged spend USD {manifest.cost_usd:.4f}")


if __name__ == "__main__":
    main()
# Edit: `json-rag -> jsonrag for consistency`
