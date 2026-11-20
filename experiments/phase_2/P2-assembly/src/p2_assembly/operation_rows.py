"""Stage 2a's per-operation rows (the P2-assembly spec, requirements 11, 24, 32 and 66): one row per W-GURU gold
operation, per 2b policy and per serialisation, read from the renders the stage already makes. They name the sixth
2b cell and give requirement 24's tie-break each cell's p95 tokens over the 2b task operations."""

from collections.abc import Collection, Iterable, Sequence
from pathlib import Path
from typing import Literal, NamedTuple, get_args

import numpy as np

from p2_assembly.operation import Policy, Render
from p2_assembly.plan_2b import Cell, PlanNames, cheapest_candidate, check_rows
from p2_assembly.serialisations import SERIALISATIONS, Serialisation

ROW_POLICIES: tuple[Policy, ...] = ("inline-stub", "pointers", "budgeted-1k")
OPERATION_ROWS = "stage_2a_operation_rows.tsv"
_POLICIES: dict[str, Policy] = {name: name for name in get_args(Policy)}
_SERIALISATIONS: dict[str, Serialisation] = {name: name for name in SERIALISATIONS}
_FLAGS: dict[str, Literal["over the node cap", "library failure"]] = {
    "over the node cap": "over the node cap",
    "library failure": "library failure",
}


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


class OperationRowsError(Exception):
    """Stage 2a's per-operation rows file cannot be read: the message names the path and the line."""


def read_operation_rows(path: Path) -> list[OperationRow]:
    """The rows `main` wrote with `tsv.format_tsv(OperationRow._fields, rows)`, as typed rows. OperationRowsError when
    the file is missing, its header is not the row's fields or a line does not read."""
    try:
        lines = path.read_text(encoding="utf-8").split("\n")
    except (OSError, UnicodeDecodeError) as error:
        raise OperationRowsError(f"{path} is unreadable ({error})") from error
    if lines[0].split("\t") != list(OperationRow._fields):
        raise OperationRowsError(f"{path} does not start with the header {list(OperationRow._fields)}")
    rows = []
    for number, line in enumerate(lines[1:], start=2):
        if line == "" and number == len(lines):
            continue  # the file's last newline
        try:
            document, operation, policy, serialisation, tokens, round_trip, flag = line.split("\t")
            if policy not in _POLICIES or serialisation not in _SERIALISATIONS:
                raise ValueError(f"unknown policy or serialisation {policy!r} {serialisation!r}")
            if round_trip not in ("True", "False", "None") or (flag != "None" and flag not in _FLAGS):
                raise ValueError("unknown round-trip or flag")
            rows.append(
                OperationRow(
                    document,
                    operation,
                    _POLICIES[policy],
                    _SERIALISATIONS[serialisation],
                    None if tokens == "None" else int(tokens),
                    None if round_trip == "None" else round_trip == "True",
                    None if flag == "None" else _FLAGS[flag],
                )
            )
        except ValueError as error:
            raise OperationRowsError(f"line {number} of {path} is unreadable ({error})") from error
    return rows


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
