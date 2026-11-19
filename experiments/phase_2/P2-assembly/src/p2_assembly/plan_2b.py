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


def freeze_plan(corpus: Path, requests: list[RequestTask], factuals: list[FactualTask]) -> Plan2b:
    """Render every 2b task operation once under inline-stub, one document held at a time. Raises HarnessBugError when
    pretty, minified or unquoted fails round-trip on any of them."""
    workload = corpus / "w-guru"
    operations: dict[str, set[str]] = defaultdict(set)
    for task in (*requests, *factuals):
        operations[task.doc].add(task.operation)
    tokens: dict[Serialisation, list[int]] = defaultdict(list)
    failed: set[Serialisation] = set()
    for doc, ids in sorted(operations.items()):
        source = load(workload, doc)
        graph = OpenApiAdapter(root=workload).build(source.document, source.uri, source.sha256)
        for operation in sorted(ids):
            for serialisation, render in render_operation(graph, operation, "inline-stub").items():
                if not render.is_round_trip:
                    if serialisation in REQUIRED:
                        raise HarnessBugError(f"{serialisation} failed round-trip on {operation}")
                    failed.add(serialisation)
                elif render.tokens is not None:
                    tokens[serialisation].append(render.tokens)
    p95: dict[Serialisation, float] = {
        name: float(np.percentile(tokens[name], 95)) for name in CANDIDATES if name not in failed
    }
    sixth = min(p95, key=lambda name: p95[name]) if p95 else None
    cells = [*FIXED_CELLS, *([Cell("inline-stub", sixth)] if sixth else [])]
    return Plan2b(SEED, requests, factuals, cells, p95, sixth, len(cells) - 1)


def main(corpus: Path, requests: Path, factuals: Path, output: Path) -> None:
    plan = freeze_plan(corpus, *load_tasks(requests, factuals))
    output.write_text(json.dumps(asdict(plan), indent=1) + "\n", encoding="utf-8")
    print(plan.render())


if __name__ == "__main__":
    main(*(Path(argument) for argument in sys.argv[1:5]))
