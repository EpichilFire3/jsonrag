"""The no-spend preflight (the P2-assembly spec, Technical constraints, with requirement 56 as Addenda 4 and 5 leave it):
before the recorded run, every per-operation step of both stages runs on the corpus's worst-case inputs, so that the
paid run does not first meet the largest ones, and the stage 2a estimator writes the ceiling record the stage requires.
No request leaves the machine: a connection to any other host fails the preflight.

The worst case of a document is its operation that reaches the most schema weight (an operation past the node cap
first), the gold field of the heaviest such operation, and, in each workload, the largest index and one query on it.
Stage 2b's steps run on the whole task set, which is small: its renders, its token counts in the three models'
tokenizers, the dry run's choice of tasks, phase 0's bridge prompts and phase 0's grader on every request task's
document. Each step has a bound; one that does not finish within it fails the preflight naming the step and the input.

    python -m p2_assembly.preflight <plan_2b.json> <output directory> <ceiling record> [--documents NAME ...]
"""

import argparse
import json
import re
import socket
import time
from collections.abc import Callable, Collection, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from jsonrag_eval.queries import Workload
from p1_retrieval.run import CORPUS, find_main_checkout
from p2_assembly.ceiling import (
    FIELDS_STEP,
    LIST_COST_STEP,
    LIST_INDEX_STEP,
    TABLES_STEP,
    current_commit,
    write_record,
)
from p2_assembly.dry_run import TOKENIZERS, Tokens, build_inventory, choose_dry_run, convergence_candidates
from p2_assembly.gates import write_record as write_json
from p2_assembly.list_cost import ListCost, choose_cells
from p2_assembly.operation import measure_references
from p2_assembly.phase_0 import Phase0, Phase0Task, check_input_tokens, harness_hashes, load_phase_0
from p2_assembly.plan_2b import Cell, Plan2b, read_plan
from p2_assembly.prompts import TaskPrompts, render_task_texts
from p2_assembly.stage_2a import Document, Measurements, _Counter, _stage_units, estimate_stage_2a
from p2_assembly.stage_limits import StageLimits, StageStopped

STEP_BOUND_SECONDS = 15 * 60  # one step on one input; a step that takes longer is a finding, not a slow run
PREFLIGHT = "preflight.json"


class PreflightFailed(Exception):
    """A step did not finish within its bound, or phase 0's harness no longer reads as it was recorded; the message
    names the step and the input."""


class OffMachineRequest(BaseException):
    """A request left the machine. A BaseException, so that no library's `except Exception` fallback swallows it."""


@contextmanager
def refuse_off_machine() -> Iterator[None]:
    """Fails every IPv4 or IPv6 connection to an address that is not this machine's loopback, for the length of the
    block. It sees Python's sockets; the tokenizers' own downloader is not one, and they are cached at pinned
    revisions."""
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex

    def check_address(sock: socket.socket, address: object) -> None:
        host = address[0] if isinstance(address, tuple) else None
        if sock.family in (socket.AF_INET, socket.AF_INET6) and host not in ("127.0.0.1", "::1", "localhost"):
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


@dataclass(frozen=True)
class StepTime:
    stage: str
    step: str
    input: str
    seconds: float


def run_bounded(stage: str, step: str, label: str, work: Callable[[Callable[[str], None]], None]) -> StepTime:
    """Runs one step on one input under STEP_BOUND_SECONDS; `work` is given the limits' progress call."""
    started = time.perf_counter()
    try:
        with StageLimits(STEP_BOUND_SECONDS) as limits:
            work(limits.progress)
    except StageStopped as stopped:
        raise PreflightFailed(
            f"{stage} step {step} did not finish in {STEP_BOUND_SECONDS} s on {label}: {stopped}"
        ) from stopped
    return StepTime(stage, step, label, time.perf_counter() - started)


def count_operations(document: Document) -> int:
    return sum(unit.type == "operation" for unit in document.graph.units)


def stage_2a_worst_case(root: Path, documents: Collection[str] | None, report: Callable[[str], None]) -> list[StepTime]:
    """Every step stage 2a runs, on the worst-case inputs the module description names."""
    units = _stage_units(root, documents)
    measurements = Measurements(_Counter())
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

    def time_operations(workload: Workload, document: Document) -> None:
        label = f"{workload}/{document.name}"
        if document.operations:
            worst = max(document.operations, key=lambda operation: weigh(document, operation))

            def tables(progress: Callable[[str], None]) -> None:
                measurements.measure(workload, document.name, document.graph, worst, progress, True)

            times.append(run_bounded("2a", TABLES_STEP, f"{label} {worst}", tables))
        if document.fields:
            target = max(document.fields, key=lambda target: weigh(document, target.operation))
            measurements.measure(workload, document.name, document.graph, target.operation, lambda _: None, True)

            def fields(progress: Callable[[str], None]) -> None:
                measurements.judge_field(workload, document, target, progress)

            times.append(run_bounded("2a", FIELDS_STEP, f"{label} {target.query}", fields))

    def time_lists(workload: Workload, document: Document) -> None:
        label = f"{workload}/{document.name}"
        query = document.queries[0]

        def measure(progress: Callable[[str], None]) -> None:
            lists.measure(workload, document, query, progress)

        times.append(run_bounded("2a", LIST_INDEX_STEP, label, lambda _: lists.prepare(document)))
        times.append(run_bounded("2a", LIST_COST_STEP, f"{label} {query.id}", measure))
        lists.release(document)

    largest: dict[Workload, Document] = {}
    for (workload, name), document in units.items():
        report(f"preflight 2a {workload}/{name}")
        time_operations(workload, document)
        if document.queries and (
            workload not in largest or count_operations(document) > count_operations(largest[workload])
        ):
            largest[workload] = document
    for workload, document in largest.items():
        time_lists(workload, document)
    return times


def stage_2b_worst_case(corpus: Path, plan: Plan2b, phase_0: Phase0, counter: _Counter) -> list[StepTime]:
    """Every per-operation step stage 2b runs that makes no call, on every task of the plan."""
    tasks = (*plan.request_tasks, *plan.factual_tasks)
    cells = [*plan.cells, *convergence_candidates(plan)]
    texts: dict[tuple[str, str], dict[Cell, str]] = {}

    def render(_: Callable[[str], None]) -> None:
        texts.update(render_task_texts(corpus, tasks, cells))

    def tokenise(progress: Callable[[str], None]) -> None:
        inventory = build_inventory(plan, TaskPrompts(corpus, phase_0), texts, phase_0)
        tokens = Tokens(counter)
        for model in TOKENIZERS:
            progress(f"2b dry-run choice {model}")
            choose_dry_run(model, plan, inventory, tokens)
            for calls in inventory.convergence.values():
                for call in calls:
                    tokens.of(model, call.messages)

    def grade(progress: Callable[[str], None]) -> None:
        for task in plan.request_tasks:
            progress(f"2b grade {task.query_id}")
            escaped, _, method = task.operation.partition("#/paths/")[2].rpartition("/")
            path = escaped.replace("~1", "/").replace("~0", "~")
            placeholders = {name: "1" for name in re.findall(r"{([^}]+)}", path)}
            reply = {"method": method.upper(), "path": path, "path_params": placeholders, "body": {}}
            phase_0.is_valid(Phase0Task(task.query_id, task.doc, (method.upper(), path), ""), json.dumps(reply))

    return [
        run_bounded("2b", "render", f"{len(tasks)} tasks in {len(cells)} cells", render),
        run_bounded("2b", "prompts and tokens", f"every prompt in {len(TOKENIZERS)} tokenizers", tokenise),
        run_bounded("2b", "phase 0 grader", f"{len(plan.request_tasks)} request tasks' documents", grade),
    ]


def run_preflight(
    plan_path: Path,
    directory: Path,
    ceiling: Path,
    corpus: Path | None = None,
    documents: Collection[str] | None = None,
    report: Callable[[str], None] = print,
) -> list[StepTime]:
    """Runs the preflight, writes the ceiling record at `ceiling` and the preflight's own record in `directory`, and
    returns the step times. PreflightFailed, or OffMachineRequest, after the record is written, when a step fails."""
    corpus = corpus or find_main_checkout() / CORPUS
    plan = read_plan(plan_path)
    times: list[StepTime] = []
    failure = ""
    estimate_minutes = 0
    try:
        with refuse_off_machine():
            phase_0 = load_phase_0(corpus)
            if mismatches := check_input_tokens(phase_0):
                raise PreflightFailed(
                    "phase 0's tasks no longer render to their recorded input tokens: " + "; ".join(mismatches)
                )
            times += stage_2a_worst_case(corpus, documents, report)
            times += stage_2b_worst_case(corpus, plan, phase_0, _Counter())
            record = estimate_stage_2a(documents, report=report, root=corpus)
            write_record(record, ceiling)
            estimate_minutes = record.ceiling_minutes
    except (PreflightFailed, OffMachineRequest) as failed:
        failure = str(failed)
    slowest = max(times, key=lambda step: step.seconds, default=None)
    write_json(
        directory,
        PREFLIGHT,
        {
            "passed": not failure,
            "failure": failure,
            "commit": current_commit(),
            "harness": harness_hashes(),
            "steps": [asdict(step) for step in times],
            "slowest": asdict(slowest) if slowest else None,
            "ceiling_minutes": estimate_minutes,
            "ceiling_record": str(ceiling),
            "paid_calls": 0,
        },
    )
    if failure:
        raise PreflightFailed(failure)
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
