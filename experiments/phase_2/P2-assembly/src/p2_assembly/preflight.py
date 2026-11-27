"""The no-spend preflight (the P2-assembly spec, Technical constraints, with requirement 56 as Addenda 4 and 5 leave it):
before the recorded run, every per-operation step of both stages runs on the corpus's worst-case inputs, so that the
paid run does not first meet the largest ones, and the stage 2a estimator writes the ceiling record the stage requires.
No request leaves the machine: a connection to any other host fails the preflight.

The worst case of a document is its operation that reaches the most schema weight (an operation past the node cap
first) and the gold field of the heaviest such operation. On the largest document that has decision queries, the list
index and the list cost run, the list cost over all of that document's queries. The record gives every step's time; no
step has a bound, and only the stall rule stops one that makes no progress, failing the preflight naming the step and
the input. The stage 2a estimator runs under the stall rule too, printing a line per unit, and fails the preflight when
its lower bound, or its ceiling, is above stage 2a's maximum (requirements 81 to 82a). Hugging Face is offline during
the run: a download is refused. Stage 2b's steps run on the whole task set, which is small: its renders, its token
counts in the three models' tokenizers, the dry run's choice of tasks, phase 0's bridge prompts and phase 0's grader on
every request task's document.

    python -m p2_assembly.preflight <plan_2b.json> <output directory> <ceiling record> [--documents NAME ...]
"""

import argparse
import ipaddress
import json
import math
import os
import random
import re
import socket
import time
from collections.abc import Callable, Collection, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from jsonrag.contracts import Frozen
from jsonrag_eval.pinned import PINS
from jsonrag_eval.queries import Workload
from p1_retrieval.run import CORPUS, find_main_checkout
from p2_assembly.ceiling import (
    FIELDS_STEP,
    LIST_COST_STEP,
    LIST_INDEX_STEP,
    TABLES_STEP,
    CeilingRecord,
    EstimatorStopped,
    current_commit,
    describe_projection,
    write_record,
)
from p2_assembly.dry_run import Tokens, build_inventory, choose_dry_run, list_convergence_candidates
from p2_assembly.gates import GateRecord, write_gate_record
from p2_assembly.list_cost import ListCost, choose_cells
from p2_assembly.operation import measure_references
from p2_assembly.phase_0 import Phase0, check_input_tokens, grader_task, hash_harness, load_phase_0
from p2_assembly.plan_2b import Cell, HarnessBugError, Plan2b, read_plan
from p2_assembly.prompts import TaskPrompts, hash_factual_prompt, render_task_texts
from p2_assembly.stage_2a import (
    Document,
    Measurements,
    TokenCounter,
    TokenizerCounter,
    estimate_stage_2a,
    find_stage_units,
)
from p2_assembly.stage_limits import STAGE_2A_MAXIMUM_MINUTES, StageLimits, StageStopped
from p2_assembly.tasks import SEED

PREFLIGHT = "preflight.json"


class PreflightFailed(Exception):
    """A step stalled, phase 0's harness no longer reads as it was recorded, or stage 2a's estimate is above its
    maximum; the message names the step and the input, or the projection."""


class OffMachineRequest(BaseException):
    """A request left the machine. A BaseException, so that no library's `except Exception` fallback swallows it."""


def is_loopback(host: object) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(str(host)).is_loopback
    except ValueError:
        return False


@contextmanager
def refuse_hub_downloads() -> Iterator[None]:
    """Sets Hugging Face offline for the length of the block, so that the tokenizers' Rust downloader, which no Python
    socket guard sees, cannot reach the network. huggingface_hub reads the variable once, at import, so its constant is
    set too."""
    with (
        mock.patch.dict(os.environ, {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}),
        mock.patch("huggingface_hub.constants.HF_HUB_OFFLINE", True),
    ):
        yield


@contextmanager
def refuse_off_machine() -> Iterator[None]:
    """Fails every IPv4 or IPv6 connection to an address that is not this machine's loopback, for the length of the
    block. It sees Python's sockets; the tokenizers' own downloader is not one, which `refuse_hub_downloads` closes."""
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex

    def check_address(sock: socket.socket, address: object) -> None:
        host = address[0] if isinstance(address, tuple) else None
        if sock.family in (socket.AF_INET, socket.AF_INET6) and not is_loopback(host):
            raise OffMachineRequest(f"the preflight tried to reach {address!r}")

    def guarded_connect(sock: socket.socket, address: "socket._Address") -> None:
        check_address(sock, address)
        connect(sock, address)

    def guarded_connect_ex(sock: socket.socket, address: "socket._Address") -> int:
        check_address(sock, address)
        return connect_ex(sock, address)

    socket.socket.connect = guarded_connect
    socket.socket.connect_ex = guarded_connect_ex
    try:
        yield
    finally:
        socket.socket.connect = connect
        socket.socket.connect_ex = connect_ex


class StepTime(Frozen):
    stage: str
    step: str
    input: str
    seconds: float


def run_bounded(
    stage: str,
    step: str,
    label: str,
    work: Callable[[Callable[[str], None]], None],
    clock: Callable[[], float] = time.monotonic,
) -> StepTime:
    """Runs one step on one input under the stall rule alone (no budget); `work` is given the limits' progress call.
    `clock` is the one the stall rule reads."""
    started = time.perf_counter()
    try:
        with StageLimits(math.inf, clock=clock) as limits:
            work(limits.progress)
    except StageStopped as stopped:
        raise PreflightFailed(f"{stage} step {step} stalled on {label}: {stopped}") from stopped
    return StepTime(stage=stage, step=step, input=label, seconds=time.perf_counter() - started)


def run_stage_2a_worst_case(
    root: Path, documents: Collection[str] | None, report: Callable[[str], None]
) -> list[StepTime]:
    """Every step stage 2a runs, on the worst-case inputs the module description names."""
    units = find_stage_units(root, documents)
    measurements = Measurements(TokenizerCounter())
    measurements.counter.count_others("")  # the tokenizers load before any step is timed
    lists = ListCost(choose_cells(None))
    times: list[StepTime] = []
    weights: dict[tuple[str, str], tuple[bool, int]] = {}

    def weigh(document: Document, operation: str) -> tuple[bool, int]:
        """An operation past the node cap has no references measured, which is not the same as reaching none."""
        key = document.name, operation
        if key not in weights:
            references = measure_references(document.graph, operation)
            is_over_cap = not references.reachable and not references.is_cycles_only_same
            weights[key] = is_over_cap, sum(references.weights.values())
        return weights[key]

    def check_ratios() -> None:
        if measurements.ratio_defects:
            raise PreflightFailed("2a render ratio under its bound: " + "; ".join(measurements.ratio_defects))

    def time_operations(workload: Workload, document: Document) -> None:
        label = f"{workload}/{document.name}"
        if document.operations:
            worst = max(document.operations, key=lambda operation: weigh(document, operation))

            def tables(progress: Callable[[str], None]) -> None:
                measurements.measure(workload, document.name, document.graph, worst, progress, True)
                check_ratios()

            times.append(run_bounded("2a", TABLES_STEP, f"{label} {worst}", tables))
        if document.fields:
            target = max(document.fields, key=lambda target: weigh(document, target.operation))
            measurements.measure(workload, document.name, document.graph, target.operation, lambda _: None, True)
            check_ratios()

            def fields(progress: Callable[[str], None]) -> None:
                measurements.judge_field(workload, document, target, progress)

            times.append(run_bounded("2a", FIELDS_STEP, f"{label} {target.query}", fields))

    def time_lists(workload: Workload, document: Document) -> None:
        label = f"{workload}/{document.name}"

        def measure(progress: Callable[[str], None]) -> None:
            for query in document.queries:
                lists.measure(workload, document, query, progress)
                if lists.ratio_defects:
                    raise PreflightFailed("2a list cost ratio under its bound: " + "; ".join(lists.ratio_defects))

        times.append(run_bounded("2a", LIST_INDEX_STEP, label, lambda _: lists.prepare(document)))
        times.append(run_bounded("2a", LIST_COST_STEP, f"{label} all {len(document.queries)} queries", measure))
        lists.release(document)

    # Per workload, the document that ranks highest by (has decision queries, operations): a subset with no queries
    # still has its largest index built.
    largest: dict[Workload, tuple[tuple[bool, int], Document]] = {}
    for (workload, name), document in units.items():
        report(f"preflight 2a {workload}/{name}")
        time_operations(workload, document)
        rank = bool(document.queries), sum(unit.type == "operation" for unit in document.graph.units)
        if workload not in largest or rank > largest[workload][0]:
            largest[workload] = rank, document
    for workload, (_, document) in largest.items():
        time_lists(workload, document)
    return times


def run_stage_2b_worst_case(
    corpus: Path,
    plan: Plan2b,
    phase_0: Phase0,
    counter: TokenCounter,
    grader_fallbacks: list[str] | None = None,
) -> list[StepTime]:
    """Every per-operation step stage 2b runs that makes no call, on every task of the plan. The ids of the tasks the
    grader step graded on a minimal request are appended to `grader_fallbacks`, when given."""
    tasks = (*plan.request_tasks, *plan.factual_tasks)
    cells = [*plan.cells, *list_convergence_candidates(plan)]
    texts: dict[tuple[str, str], dict[Cell, str]] = {}

    def render(_: Callable[[str], None]) -> None:
        try:
            texts.update(render_task_texts(corpus, tasks, cells))
        except HarnessBugError as bug:
            raise PreflightFailed(f"2b render: {bug}") from bug

    def tokenise(progress: Callable[[str], None]) -> None:
        inventory = build_inventory(plan, TaskPrompts(corpus, phase_0), texts, phase_0)
        tokens = Tokens(counter)
        for model in PINS:
            progress(f"2b dry-run choice {model}")
            choose_dry_run(model, plan, inventory, tokens)
            for calls in inventory.convergence.values():
                for call in calls:
                    tokens.count(model, call.messages)

    def grade(progress: Callable[[str], None]) -> None:
        saved = random.getstate()
        random.seed(SEED)  # the selftest's pattern strings come from the global random (exrex)
        try:
            for task in plan.request_tasks:
                progress(f"2b grade {task.query_id}")
                gold = grader_task(task)
                try:
                    request = phase_0.build_gold_request(gold)
                except re.error:  # a pattern Python's re rejects, such as \p{L}: no string can be drawn for it
                    progress(f"2b grade {task.query_id}: the selftest cannot draw a string for a pattern")
                    if grader_fallbacks is not None:
                        grader_fallbacks.append(task.query_id)
                    request = {"method": gold.gold[0], "path": gold.gold[1]}
                phase_0.is_valid(gold, json.dumps(request))
        finally:
            random.setstate(saved)

    return [
        run_bounded("2b", "render", f"{len(tasks)} tasks in {len(cells)} cells", render),
        run_bounded("2b", "prompts and tokens", f"every prompt in {len(PINS)} tokenizers", tokenise),
        run_bounded("2b", "phase 0 grader", f"{len(plan.request_tasks)} request tasks' documents", grade),
    ]


class PreflightRecord(GateRecord):
    failure: str
    commit: str
    harness: dict[str, str]  # sha256 of phase 0's grader, render and prompt files
    prompts: dict[str, str]  # sha256 of the factual prompt
    steps: list[StepTime]
    slowest: StepTime | None
    ceiling_minutes: int
    ceiling_record: str
    paid_calls: int
    # ids of the request tasks whose pattern Python's re rejects: phase 0's grader step graded each on a minimal
    # method and path request, because the selftest could not draw a string for it
    grader_fallbacks: tuple[str, ...] = ()


def unmeasured_ceiling() -> CeilingRecord:
    """A ceiling record for a run that skipped the estimator: stage 2a's maximum as its ceiling, an estimate of 0
    and an empty sample, which is how the verdict tells it from a measured one."""
    return CeilingRecord(
        estimate_seconds=0.0,
        ceiling_minutes=STAGE_2A_MAXIMUM_MINUTES,
        steps=(TABLES_STEP, FIELDS_STEP, LIST_INDEX_STEP, LIST_COST_STEP),
        sample={},
        commit=current_commit(),
        maximum_minutes=STAGE_2A_MAXIMUM_MINUTES,
        step_seconds={},
    )


def run_preflight(
    plan_path: Path,
    directory: Path,
    ceiling: Path,
    corpus: Path | None = None,
    documents: Collection[str] | None = None,
    report: Callable[[str], None] = print,
    clock: Callable[[], float] = time.perf_counter,
    is_estimating: bool = True,
) -> list[StepTime]:
    """Runs the preflight, writes the ceiling record at `ceiling` and the preflight's own record in `directory` and
    returns the step times. When a step fails, the record is written and the failure itself is raised after it:
    PreflightFailed, or OffMachineRequest unchanged. `clock` is the one the stage 2a estimator times its units on and
    its stall rule reads."""
    corpus = corpus or find_main_checkout() / CORPUS
    plan = read_plan(plan_path)
    times: list[StepTime] = []
    failed: PreflightFailed | OffMachineRequest | None = None
    estimate_minutes = 0
    fallbacks: list[str] = []
    try:
        with refuse_hub_downloads(), refuse_off_machine():
            phase_0 = load_phase_0(corpus)
            if mismatches := check_input_tokens(phase_0):
                raise PreflightFailed(
                    "phase 0's tasks no longer render to their recorded input tokens: " + "; ".join(mismatches)
                )
            times += run_stage_2a_worst_case(corpus, documents, report)
            times += run_stage_2b_worst_case(corpus, plan, phase_0, TokenizerCounter(), fallbacks)
            records: list[CeilingRecord] = []

            def estimate(progress: Callable[[str], None]) -> None:
                def report_and_progress(line: str) -> None:
                    report(line)
                    progress(line)

                try:
                    records.append(estimate_stage_2a(documents, report=report_and_progress, root=corpus, clock=clock))
                except EstimatorStopped as stopped:
                    raise PreflightFailed(str(stopped)) from stopped

            if is_estimating:
                run_bounded("2a", "estimator", "the sampled units", estimate, clock)
                record = records[0]
            else:
                record = unmeasured_ceiling()
                report(
                    f"estimator skipped: stage 2a runs under its {record.ceiling_minutes}-minute maximum, unmeasured"
                )
            write_record(record, ceiling)
            estimate_minutes = record.ceiling_minutes
            if record.ceiling_minutes > record.maximum_minutes:
                raise PreflightFailed(
                    "stage 2a's ceiling is above its maximum\n"
                    + describe_projection(record.step_seconds, record.ceiling_minutes, record.maximum_minutes)
                )
    except (PreflightFailed, OffMachineRequest) as caught:
        failed = caught
    write_gate_record(
        PreflightRecord(
            has_passed=failed is None,
            failure=str(failed or ""),
            commit=current_commit(),
            harness=hash_harness(),
            prompts={"factual": hash_factual_prompt()},
            steps=times,
            slowest=max(times, key=lambda step: step.seconds, default=None),
            ceiling_minutes=estimate_minutes,
            ceiling_record=str(ceiling),
            paid_calls=0,
            grader_fallbacks=tuple(fallbacks),
        ),
        directory / PREFLIGHT,
    )
    if failed is not None:
        raise failed
    return times


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m p2_assembly.preflight", description="The no-spend preflight.")
    parser.add_argument("plan", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("ceiling", type=Path)
    parser.add_argument("--documents", nargs="+", help="run on only these documents (a scratch subset)")
    arguments = parser.parse_args(argv)
    times = run_preflight(arguments.plan, arguments.directory, arguments.ceiling, documents=arguments.documents)
    for step in times:
        print(f"{step.stage} {step.step}: {step.seconds:.1f} s on {step.input}")
    slowest = max(times, key=lambda step: step.seconds)
    print(f"slowest: {slowest.stage} {slowest.step} {slowest.seconds:.1f} s on {slowest.input}; no paid call was made")


if __name__ == "__main__":
    main()
