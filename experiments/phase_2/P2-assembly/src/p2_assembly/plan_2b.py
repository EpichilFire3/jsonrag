"""The frozen plan of stage 2b (the P2-assembly spec, requirements 11, 12, 16 and 32, with Addendum 5's requirement 60):
the fixed task list, the cell list around the anchor and the name of the sixth cell, written before any LLM call.

The request tasks and the factual tasks are read from the records `p2_assembly.tasks` and `p2_assembly.factual_tasks`
wrote. The sixth cell is the cheapest of ts-like, yaml and flat-paths by p95 o200k_base tokens over the 2b task
operations, inline-stub rendered, among those whose every render round-trips.

    python -m p2_assembly.plan_2b <corpus directory> <request_tasks.json> <factual_tasks.json> <output.json>
"""

import hashlib
import json
import sys
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import NamedTuple

import numpy as np

from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter
from p2_assembly.factual_tasks import FactualTask, derive_task_id
from p2_assembly.operation import Policy, Render, ratio_defects, render_operation
from p2_assembly.serialisations import Serialisation
from p2_assembly.tasks import SEED, RequestTask

CANDIDATES: tuple[Serialisation, ...] = ("ts-like", "yaml", "flat-paths")
REQUIRED: tuple[Serialisation, ...] = ("pretty", "minified", "unquoted")


class Cell(NamedTuple):
    policy: Policy
    serialisation: Serialisation

    @property
    def label(self) -> str:
        return f"{self.policy} + {self.serialisation}"


ANCHOR = Cell("inline-stub", "minified")
# Requirement 16: the anchor first, then four more; decide_cells appends the sixth. Deref-control + pretty is measured
# in 2a only.
FIXED_CELLS = (
    ANCHOR,
    Cell("pointers", "minified"),
    Cell("budgeted-1k", "minified"),
    Cell("inline-stub", "pretty"),
    Cell("inline-stub", "unquoted"),
)
# Requirement 65: every serialisation 2b sends, under the policy of each cell it is sent in, is checked for round-trip.
CHECKED_CELLS = (*FIXED_CELLS, *(Cell("inline-stub", name) for name in CANDIDATES))


# One checked render without its text: operation id, policy, serialisation, o200k_base tokens, round-trip result.
# A render with no text (over the node cap) has None for both.
CheckedRow = tuple[str, Policy, Serialisation, int | None, bool | None]


class HarnessBugError(Exception):
    """A serialisation 2b depends on failed round-trip on a task operation: requirement 32 stops the run."""


@dataclass(frozen=True)
class Plan2b:
    seed: int
    request_tasks: list[RequestTask]
    factual_tasks: list[FactualTask]  # no query ids, requirement 60
    cells: list[Cell]  # the anchor first
    p95_tokens: dict[Serialisation, float]  # every candidate with a measured render, round-trip or not
    round_trip: dict[Serialisation, bool]  # per serialisation: every checked render in every 2b cell round-tripped
    over_cap: list[str]  # "policy operation" of each checked render over the node cap, not a round-trip failure
    sixth: Serialisation | None  # None when no candidate passed
    holm_contrasts: int  # the non-anchor cells that ran in the six-cell stage
    # Requirement 70: per task id, per cell label, the sha256 of the task operation's render text in that cell; which
    # rows share one call is known from it before spend. A render with no text (over the node cap) has no entry.
    render_hashes: dict[str, dict[str, str]] = field(default_factory=dict)


def report(plan: Plan2b) -> str:
    """The task counts, the cells, each candidate's p95 tokens with its round-trip result, the renders over the cap,
    the sixth cell and the size of the Holm family."""
    lines = [f"{len(plan.request_tasks)} request tasks, {len(plan.factual_tasks)} factual tasks"]
    lines += [f"cell {n}: {cell.policy} + {cell.serialisation}" for n, cell in enumerate(plan.cells, 1)]
    lines += [
        f"p95 o200k_base tokens, {name}: {p95:.0f}, round-trip {'passed' if plan.round_trip.get(name) else 'failed'}"
        for name, p95 in plan.p95_tokens.items()
    ]
    lines += [f"over the node cap, not a round-trip failure: {item}" for item in plan.over_cap]
    lines.append(f"sixth cell: {plan.sixth or 'none passed round-trip'}; Holm family {plan.holm_contrasts} contrasts")
    return "\n".join(lines)


def load_tasks(requests: Path, factuals: Path) -> tuple[list[RequestTask], list[FactualTask]]:
    return (
        [RequestTask(**row) for row in json.loads(requests.read_text(encoding="utf-8"))["tasks"]],
        [FactualTask(**row) for row in json.loads(factuals.read_text(encoding="utf-8"))["tasks"]],
    )


def read_plan(path: Path) -> Plan2b:
    """The frozen plan as `main` wrote it."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Plan2b(
        **{
            **raw,
            "request_tasks": [RequestTask(**row) for row in raw["request_tasks"]],
            "factual_tasks": [FactualTask(**row) for row in raw["factual_tasks"]],
            "cells": [Cell(*cell) for cell in raw["cells"]],
        }
    )


class PlanNames(NamedTuple):
    """What the frozen plan holds that stage 2a checks: its sixth serialisation and its task operations."""

    sixth: Serialisation | None
    operations: frozenset[tuple[str, str]]  # (document, operation id)


def read_plan_names(path: Path) -> PlanNames:
    plan = json.loads(path.read_text(encoding="utf-8"))
    tasks = (*plan["request_tasks"], *plan["factual_tasks"])
    return PlanNames(plan["sixth"], frozenset((task["doc"], task["operation"]) for task in tasks))


class CellDecision(NamedTuple):
    cells: list[Cell]  # the anchor first
    sixth: Serialisation | None
    holm_contrasts: int  # the non-anchor cells


def cheapest_candidate(
    round_trip: dict[Serialisation, bool], p95_tokens: dict[Serialisation, float]
) -> Serialisation | None:
    """Requirement 11: the cheapest of CANDIDATES by p95 tokens among those that round-tripped; None when none did.
    A candidate absent from either map counts as not measured and is left out."""
    passed = {name: p95_tokens[name] for name in CANDIDATES if round_trip.get(name, False) and name in p95_tokens}
    return min(passed, key=lambda name: passed[name]) if passed else None


def decide_cells(round_trip: dict[Serialisation, bool], p95_tokens: dict[Serialisation, float]) -> CellDecision:
    """Decide the 2b cell list from measurements, with no rendering.

    `round_trip` maps a serialisation to whether every render of it over the task operations round-tripped; a
    serialisation absent from it counts as not measured and fails. `p95_tokens` maps a serialisation to its p95
    o200k_base tokens over those operations; only candidates that round-tripped are read from it.

    Raises HarnessBugError when pretty, minified or unquoted did not round-trip (requirement 32). Otherwise the sixth
    serialisation is the cheapest, by p95 tokens, of the CANDIDATES that round-tripped; the cells are FIXED_CELLS plus
    inline-stub with the sixth, and the Holm family is every cell but the anchor. When no candidate passed there is no
    sixth: five cells and a Holm family of four contrasts.
    """
    broken = [name for name in REQUIRED if not round_trip.get(name, False)]
    if broken:
        raise HarnessBugError(f"{', '.join(broken)} failed round-trip on a task operation")
    sixth = cheapest_candidate(round_trip, p95_tokens)
    cells = [*FIXED_CELLS, *([Cell("inline-stub", sixth)] if sixth else [])]
    return CellDecision(cells, sixth, len(cells) - 1)


class RenderChecks(NamedTuple):
    round_trip: dict[Serialisation, bool]
    p95_tokens: dict[Serialisation, float]
    over_cap: list[str]


def required_failures(rows: Iterable[CheckedRow]) -> list[str]:
    """ "<operation id> <policy> <serialisation>" of each row where pretty, minified or unquoted failed round-trip, in
    input order (requirement 32). A row with no text is not a failure."""
    return [
        f"{operation} {policy} {serialisation}"
        for operation, policy, serialisation, _, is_round_trip in rows
        if serialisation in REQUIRED and is_round_trip is False
    ]


def check_rows(rows: Iterable[CheckedRow]) -> tuple[RenderChecks, list[str]]:
    """Requirements 11 and 65's bookkeeping over rows, the one place it is written: `freeze_plan` reaches it through
    `check_renders` and stage 2a over its own rows. Only the (policy, serialisation) pairs in CHECKED_CELLS are read.

    Returns `RenderChecks`, and the `required_failures` among the checked rows; raising on them is the caller's:
    - `round_trip`: per serialisation, True when every checked row of it, in every cell, round-tripped. A
      serialisation with no checked row that carries a result (all over the cap, or never given) is absent.
    - `p95_tokens`: per CANDIDATE, p95 o200k_base tokens over its inline-stub rows that have a token count, whether
      or not they round-tripped; absent when it has none.
    - `over_cap`: "<policy> <operation id>" for each checked row whose round-trip result is None, once each, in
      first-seen order. Such a row is not a round-trip failure and is read for nothing else."""
    checked = [row for row in rows if Cell(row[1], row[2]) in CHECKED_CELLS]
    tokens: dict[Serialisation, list[int]] = defaultdict(list)
    round_trip: dict[Serialisation, bool] = {}
    over_cap: list[str] = []
    for operation, policy, serialisation, count, is_round_trip in checked:
        if is_round_trip is None:
            item = f"{policy} {operation}"
            if item not in over_cap:
                over_cap.append(item)
            continue
        round_trip[serialisation] = round_trip.get(serialisation, True) and is_round_trip
        if policy == ANCHOR.policy and count is not None:
            tokens[serialisation].append(count)
    p95 = {name: float(np.percentile(tokens[name], 95)) for name in CANDIDATES if tokens[name]}
    return RenderChecks(round_trip, p95, over_cap), required_failures(checked)


def check_renders(renders: Iterable[tuple[str, Policy, dict[Serialisation, Render]]]) -> RenderChecks:
    """`check_rows` over renders given as plain values: (operation id, policy, the render_operation result for that
    policy: serialisation to Render), read once, lazily.

    Raises HarnessBugError, after reading every render, when a checked pretty, minified or unquoted render has
    `is_round_trip` False. The text is "failed round-trip, so no plan is frozen: " followed by
    "<operation id> <policy> <serialisation>" for each such render, in input order, joined by "; ". A render whose
    ratio to minified is under its bound (requirement 80) raises it the same way, naming each with its pass and ratio."""
    defects: list[str] = []

    def rows() -> Iterator[CheckedRow]:
        for operation, policy, by_serialisation in renders:
            defects.extend(ratio_defects(operation, policy, by_serialisation))
            for serialisation, render in by_serialisation.items():
                yield operation, policy, serialisation, render.tokens, render.is_round_trip

    checks, failures = check_rows(rows())
    if failures:
        raise HarnessBugError("failed round-trip, so no plan is frozen: " + "; ".join(failures))
    if defects:
        raise HarnessBugError("ratio under its bound, so no plan is frozen: " + "; ".join(defects))
    return checks


def freeze_plan(corpus: Path, requests: list[RequestTask], factuals: list[FactualTask]) -> Plan2b:
    """Render every 2b task operation once per policy of CHECKED_CELLS, one document held at a time, check the renders
    with `check_renders`, then hand its round-trip results and p95 tokens to `decide_cells`. Raises HarnessBugError as
    `check_renders` does; `main` then writes no plan and exits with the error."""
    workload = corpus / "w-guru"
    operations: dict[str, set[str]] = defaultdict(set)
    for task in (*requests, *factuals):
        operations[task.doc].add(task.operation)
    policies = list(dict.fromkeys(cell.policy for cell in CHECKED_CELLS))

    hashes: dict[tuple[str, Policy, Serialisation], str] = {}

    def renders() -> Iterator[tuple[str, Policy, dict[Serialisation, Render]]]:
        for doc, ids in sorted(operations.items()):
            source = load(workload, doc)
            graph = OpenApiAdapter(root=workload).build(source.document, source.uri, source.sha256)
            for operation in sorted(ids):
                for policy in policies:
                    rendered = render_operation(graph, operation, policy)
                    hashes.update(
                        {
                            (operation, policy, serialisation): hashlib.sha256(render.text.encode()).hexdigest()
                            for serialisation, render in rendered.items()
                            if render.tokens is not None
                        }
                    )
                    yield operation, policy, rendered

    round_trip, p95, over_cap = check_renders(renders())
    cells, sixth, holm = decide_cells(round_trip, p95)
    render_hashes = {
        derive_task_id(task): {
            cell.label: hashes[task.operation, cell.policy, cell.serialisation]
            for cell in cells
            if (task.operation, cell.policy, cell.serialisation) in hashes
        }
        for task in (*requests, *factuals)
    }
    return Plan2b(SEED, requests, factuals, cells, p95, round_trip, over_cap, sixth, holm, render_hashes)


def main(corpus: Path, requests: Path, factuals: Path, output: Path) -> None:
    plan = freeze_plan(corpus, *load_tasks(requests, factuals))
    output.write_text(json.dumps(asdict(plan), indent=1) + "\n", encoding="utf-8")
    print(report(plan))


if __name__ == "__main__":
    main(*(Path(argument) for argument in sys.argv[1:5]))
