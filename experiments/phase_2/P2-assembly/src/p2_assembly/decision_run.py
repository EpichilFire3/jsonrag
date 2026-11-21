"""The decision rule run over a recorded stage 2b (the P2-assembly spec, requirements 38, 45, 64 and 70 and the decision
D14): what `decision.decide`, which is pure, cannot do itself. It reads the run directory's rows and status, grades the
rows with phase 0's grader and, when the rule names a convergence cell whose rows are absent, runs it through
`stage_2b.run_convergence`, one cell and no repeat, then decides again.

`decide_from_records` reruns the rule from the records alone, sending nothing."""

import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple

from jsonrag_eval.spend import CostLog
from p2_assembly.decision import Decision, decide
from p2_assembly.dry_run import Inventory
from p2_assembly.gates import Endpoint
from p2_assembly.grading import GradedRow, Grader
from p2_assembly.operation_rows import OperationRow, read_operation_rows
from p2_assembly.phase_0 import Phase0
from p2_assembly.plan_2b import Plan2b, read_plan
from p2_assembly.stage_2b import (
    CONVERGENCE_STAGE,
    STALL_SECONDS,
    RunRecordError,
    RunStatus,
    read_rows,
    read_status,
    run_convergence,
)


class RecordedRun(NamedTuple):
    """What the records alone give: the frozen plan, the run's status, its graded rows, stage 2a's per-operation rows
    and the Decision of the rule over them."""

    plan: Plan2b
    status: RunStatus
    graded: list[GradedRow]
    operation_rows: list[OperationRow]
    decision: Decision


def grade_records(directory: Path, grader: Grader) -> tuple[RunStatus, list[GradedRow]]:
    """The run directory's status and its rows graded. RunRecordError when the directory holds no run status."""
    status = read_status(directory)
    if status is None:
        raise RunRecordError(f"{directory} holds no run status")
    return status, [grader.grade(row) for row in read_rows(directory)]


def read_recorded_run(directory: Path, plan_path: Path, operation_rows_path: Path, phase_0: Phase0) -> RecordedRun:
    """The rule rerun from the records alone: the run directory's rows and status, the frozen plan, stage 2a's
    per-operation rows file and phase 0's tables for the grader."""
    plan = read_plan(plan_path)
    status, graded = grade_records(directory, Grader(phase_0, plan))
    operation_rows = read_operation_rows(operation_rows_path)
    return RecordedRun(plan, status, graded, operation_rows, decide(graded, plan, operation_rows, status))


def decide_from_records(directory: Path, plan_path: Path, operation_rows_path: Path, phase_0: Phase0) -> Decision:
    """The same Decision `decide_run` ends with, from the records alone (`read_recorded_run`)."""
    return read_recorded_run(directory, plan_path, operation_rows_path, phase_0).decision


def decide_run(
    endpoint: Endpoint,
    plan: Plan2b,
    inventory: Inventory,
    directory: Path,
    cost_log: CostLog,
    phase_0: Phase0,
    operation_rows: Sequence[OperationRow],
    clock: Callable[[], float] = time.monotonic,
    stall_seconds: float = STALL_SECONDS,
    print_progress: Callable[[str], None] = print,
) -> Decision:
    """Grades the run's rows, decides and, when the rule names a convergence cell whose rows are absent, runs it in the
    same directory (`run_convergence`), regrades and decides again; the final Decision. A convergence stage a pause
    left is resumed too: its cell is found from the six-cell rows alone, since the convergence rows so far would make
    the rule wait for the rest. A convergence run that pauses or stops gives the no-default Decision of its status."""
    grader = Grader(phase_0, plan)
    status, graded = grade_records(directory, grader)
    decision = decide(graded, plan, operation_rows, status)
    cell = decision.convergence if decision.default is None and decision.state == "complete" else None
    if status.state in ("paused", "running") and status.stage == CONVERGENCE_STAGE:
        labels = {cell.label for cell in plan.cells}
        six_cell_rows = [row for row in graded if row.cell in labels]
        cell = decide(six_cell_rows, plan, operation_rows, status.model_copy(update={"state": "complete"})).convergence
    if cell is None:
        return decision
    status = run_convergence(endpoint, plan, inventory, directory, cell, cost_log, clock, stall_seconds, print_progress)
    graded = [grader.grade(row) for row in read_rows(directory)]
    return decide(graded, plan, operation_rows, status)
