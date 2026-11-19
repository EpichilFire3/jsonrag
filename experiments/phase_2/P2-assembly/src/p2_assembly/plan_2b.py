"""The frozen plan of stage 2b (the P2-assembly spec, requirements 11, 12, 16 and 32, with Addendum 5's requirement 60):
the fixed task list, the cell list around the anchor and the name of the sixth cell, written before any LLM call.

The request tasks and the factual tasks are read from the records `p2_assembly.tasks` and `p2_assembly.factual_tasks`
wrote. The sixth cell is the cheapest of ts-like, yaml and flat-paths by p95 o200k_base tokens over the 2b task
operations, inline-stub rendered, among those whose every render round-trips.

    python -m p2_assembly.plan_2b <corpus directory> <request_tasks.json> <factual_tasks.json> <output.json>
"""

import json
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np

from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter
from p2_assembly.factual_tasks import FactualTask
from p2_assembly.operation import Policy, render_operation
from p2_assembly.serialisations import Serialisation
from p2_assembly.tasks import SEED, RequestTask

CANDIDATES: tuple[Serialisation, ...] = ("ts-like", "yaml", "flat-paths")
REQUIRED: tuple[Serialisation, ...] = ("pretty", "minified", "unquoted")


class Cell(NamedTuple):
    policy: Policy
    serialisation: Serialisation


ANCHOR = Cell("inline-stub", "minified")
# Requirement 16: the anchor first, then the other five. The sixth is appended by freeze_plan. Deref-control + pretty
# is measured in 2a only.
FIXED_CELLS = (
    ANCHOR,
    Cell("pointers", "minified"),
    Cell("budgeted-1k", "minified"),
    Cell("inline-stub", "pretty"),
    Cell("inline-stub", "unquoted"),
)


class HarnessBugError(Exception):
    """A serialisation 2b depends on failed round-trip on a task operation: requirement 32 stops the run."""


@dataclass(frozen=True)
class Plan2b:
    seed: int
    request_tasks: list[RequestTask]
    factual_tasks: list[FactualTask]  # no query ids, requirement 60
    cells: list[Cell]  # the anchor first
    p95_tokens: dict[Serialisation, float]  # each candidate that passed round-trip, o200k_base over the task operations
    sixth: Serialisation | None  # None when no candidate passed
    holm_contrasts: int  # the non-anchor cells that ran in the six-cell stage

    def render(self) -> str:
        lines = [f"{len(self.request_tasks)} request tasks, {len(self.factual_tasks)} factual tasks"]
        lines += [f"cell {n}: {cell.policy} + {cell.serialisation}" for n, cell in enumerate(self.cells, 1)]
        lines += [f"p95 o200k_base tokens, {name}: {p95:.0f}" for name, p95 in self.p95_tokens.items()]
        lines.append(
            f"sixth cell: {self.sixth or 'none passed round-trip'}; Holm family {self.holm_contrasts} contrasts"
        )
        return "\n".join(lines)


def load_tasks(requests: Path, factuals: Path) -> tuple[list[RequestTask], list[FactualTask]]:
    return (
        [RequestTask(**row) for row in json.loads(requests.read_text(encoding="utf-8"))["tasks"]],
        [FactualTask(**row) for row in json.loads(factuals.read_text(encoding="utf-8"))["tasks"]],
    )


class CellDecision(NamedTuple):
    cells: list[Cell]  # the anchor first
    sixth: Serialisation | None
    holm_contrasts: int  # the non-anchor cells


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
    passed = {name: p95_tokens[name] for name in CANDIDATES if round_trip.get(name, False)}
    sixth = min(passed, key=lambda name: passed[name]) if passed else None
    cells = [*FIXED_CELLS, *([Cell("inline-stub", sixth)] if sixth else [])]
    return CellDecision(cells, sixth, len(cells) - 1)


def freeze_plan(corpus: Path, requests: list[RequestTask], factuals: list[FactualTask]) -> Plan2b:
    """Render every 2b task operation once under inline-stub, one document held at a time, then hand the round-trip
    results and p95 tokens to `decide_cells`. Raises HarnessBugError when pretty, minified or unquoted fails
    round-trip on any of them."""
    workload = corpus / "w-guru"
    operations: dict[str, set[str]] = defaultdict(set)
    for task in (*requests, *factuals):
        operations[task.doc].add(task.operation)
    tokens: dict[Serialisation, list[int]] = defaultdict(list)
    round_trip: dict[Serialisation, bool] = {}
    for doc, ids in sorted(operations.items()):
        source = load(workload, doc)
        graph = OpenApiAdapter(root=workload).build(source.document, source.uri, source.sha256)
        for operation in sorted(ids):
            for serialisation, render in render_operation(graph, operation, "inline-stub").items():
                round_trip[serialisation] = round_trip.get(serialisation, True) and render.is_round_trip
                if render.is_round_trip and render.tokens is not None:
                    tokens[serialisation].append(render.tokens)
    p95 = {name: float(np.percentile(tokens[name], 95)) for name in CANDIDATES if round_trip.get(name, False)}
    cells, sixth, holm = decide_cells(round_trip, p95)
    return Plan2b(SEED, requests, factuals, cells, p95, sixth, holm)


def main(corpus: Path, requests: Path, factuals: Path, output: Path) -> None:
    plan = freeze_plan(corpus, *load_tasks(requests, factuals))
    output.write_text(json.dumps(asdict(plan), indent=1) + "\n", encoding="utf-8")
    print(plan.render())


if __name__ == "__main__":
    main(*(Path(argument) for argument in sys.argv[1:5]))
