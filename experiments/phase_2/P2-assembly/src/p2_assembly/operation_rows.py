"""Stage 2a's per-operation rows (the P2-assembly spec, requirements 11, 24, 32 and 66): one row per W-GURU gold
operation, per 2b policy and per serialisation, read from the renders the stage already makes. They name the sixth
2b cell and give requirement 24's tie-break each cell's p95 tokens over the 2b task operations."""

import json
from collections.abc import Collection, Iterable, Sequence
from pathlib import Path
from typing import Literal, NamedTuple

import numpy as np

from p2_assembly.operation import Policy, Render
from p2_assembly.plan_2b import ANCHOR, CANDIDATES, REQUIRED, Cell, decide_cells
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


class PlanNames(NamedTuple):
    """What the frozen plan holds that stage 2a checks: its sixth serialisation and its task operations."""

    sixth: Serialisation | None
    operations: frozenset[tuple[str, str]]  # (document, operation id)


def read_plan_names(path: Path) -> PlanNames:
    plan = json.loads(path.read_text(encoding="utf-8"))
    tasks = (*plan["request_tasks"], *plan["factual_tasks"])
    return PlanNames(plan["sixth"], frozenset((task["doc"], task["operation"]) for task in tasks))


def make_rows(
    document: str, operation: str, policy: Policy, renders: Iterable[tuple[Serialisation, Render]]
) -> list[OperationRow]:
    return [
        OperationRow(
            document,
            operation,
            policy,
            serialisation,
            render.tokens,
            render.is_round_trip,
            "library failure" if render.library_failure else "over the node cap" if render.is_over_cap else None,
        )
        for serialisation, render in renders
    ]


def p95_tokens(rows: Iterable[OperationRow], cell: Cell, operations: Collection[tuple[str, str]]) -> float | None:
    """The cell's p95 o200k_base tokens over the rows of `operations` (document, id), None when none has a count."""
    counts = [
        row.tokens
        for row in rows
        if (row.policy, row.serialisation) == cell and (row.document, row.operation) in operations and row.tokens
    ]
    return float(np.percentile(counts, 95)) if counts else None


def name_sixth(rows: Sequence[OperationRow], operations: Collection[tuple[str, str]]) -> Serialisation | None:
    """Requirement 11, by the rule the plan applies: the cheapest candidate by inline-stub p95 over `operations`,
    among those whose every inline-stub render there round-trips."""
    in_scope = [row for row in rows if row.policy == ANCHOR.policy and (row.document, row.operation) in operations]
    round_trip: dict[Serialisation, bool] = {}
    for row in in_scope:
        if row.is_round_trip is not None:
            round_trip[row.serialisation] = round_trip.get(row.serialisation, True) and row.is_round_trip
    p95: dict[Serialisation, float] = {}
    for name in CANDIDATES:
        if (value := p95_tokens(in_scope, Cell(ANCHOR.policy, name), operations)) is not None:
            p95[name] = value
    return decide_cells(round_trip, p95).sixth


def find_stop(rows: Sequence[OperationRow], plan: PlanNames | None) -> str:
    """Why the run stops, or "" when it continues: a pretty, minified or unquoted row that fails round-trip under any
    policy (requirement 32), else the rows' sixth cell differing from the plan's (requirement 66). Without a plan, or
    with no row of a task operation (a scratch run on other documents), only the first is checked."""
    failures = [
        f"{row.document} {row.operation} {row.policy} {row.serialisation}"
        for row in rows
        if row.serialisation in REQUIRED and row.is_round_trip is False
    ]
    if failures:
        return "failed round-trip, a harness bug: " + "; ".join(failures)
    if plan is None or not any((row.document, row.operation) in plan.operations for row in rows):
        return ""
    named = name_sixth(rows, plan.operations)
    if named == plan.sixth:
        return ""
    return f"the rows name {named or 'no sixth cell'} and the plan names {plan.sixth or 'no sixth cell'}"
