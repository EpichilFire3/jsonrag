"""Stage 2a's per-operation rows (the P2-assembly spec, requirements 11, 24, 32 and 66): one row per W-GURU gold
operation, per 2b policy and per serialisation, read from the renders the stage already makes. They name the sixth
2b cell and give requirement 24's tie-break each cell's p95 tokens over the 2b task operations."""

from collections.abc import Collection, Iterable, Sequence
from typing import Literal, NamedTuple

import numpy as np

from p2_assembly.operation import Policy, Render
from p2_assembly.plan_2b import Cell, PlanNames, cheapest_candidate, check_rows
from p2_assembly.serialisations import Serialisation

ROW_POLICIES: tuple[Policy, ...] = ("inline-stub", "pointers", "budgeted-1k")


class OperationRow(NamedTuple):
    document: str
    operation: str  # the unit id, as the 2b tasks name it
    policy: Policy
    serialisation: Serialisation
    tokens: int | None  # o200k_base; None for a render with no text
    is_round_trip: bool | None  # None for a render with no text
    flag: Literal["over the node cap", "library failure"] | None


class SixthCheck(NamedTuple):
    """The sixth cell the rows name against the plan's. `rows_sixth` is None when the rows name no cell or the
    comparison was not made; `measured` of the plan's `expected` task operations have rows."""

    rows_sixth: Serialisation | None
    plan_sixth: Serialisation | None
    outcome: Literal["same", "differs", "not checked"]
    measured: int
    expected: int

    @property
    def stop(self) -> str:
        """Both names when they differ, else empty."""
        if self.outcome != "differs":
            return ""
        rows, plan = self.rows_sixth or "no sixth cell", self.plan_sixth or "no sixth cell"
        return f"the rows name {rows} and the plan names {plan}"


def make_rows(
    document: str, operation: str, policy: Policy, renders: Iterable[tuple[Serialisation, Render]]
) -> list[OperationRow]:
    rows = []
    for serialisation, render in renders:
        outcome = render.outcome
        flag = None if outcome == "rendered" else outcome
        rows.append(OperationRow(document, operation, policy, serialisation, render.tokens, render.is_round_trip, flag))
    return rows


def p95_tokens(rows: Iterable[OperationRow], cell: Cell, operations: Collection[tuple[str, str]]) -> float | None:
    """The cell's p95 o200k_base tokens over the rows of `operations` (document, id), None when none has a count."""
    counts = [
        row.tokens
        for row in rows
        if (row.policy, row.serialisation) == cell and (row.document, row.operation) in operations and row.tokens
    ]
    return float(np.percentile(counts, 95)) if counts else None


def name_sixth(rows: Sequence[OperationRow], operations: Collection[tuple[str, str]]) -> Serialisation | None:
    """Requirement 11 over the rows of `operations`, by the plan's own rule (`plan_2b.check_rows`); None when no
    candidate can be named, whatever the rows hold. A required serialisation's failure stops the run in stage 2a, not
    here."""
    in_scope = [
        (row.operation, row.policy, row.serialisation, row.tokens, row.is_round_trip)
        for row in rows
        if (row.document, row.operation) in operations
    ]
    checks, _ = check_rows(in_scope)
    return cheapest_candidate(checks.round_trip, checks.p95_tokens)


def check_sixth(rows: Sequence[OperationRow], plan: PlanNames) -> SixthCheck:
    """Names the sixth cell from the rows and compares it with the plan's, only when every task operation of the plan
    has rows; otherwise the comparison is "not checked"."""
    measured = len({(row.document, row.operation) for row in rows} & plan.operations)
    if measured < len(plan.operations):
        return SixthCheck(None, plan.sixth, "not checked", measured, len(plan.operations))
    named = name_sixth(rows, plan.operations)
    return SixthCheck(named, plan.sixth, "same" if named == plan.sixth else "differs", measured, measured)
