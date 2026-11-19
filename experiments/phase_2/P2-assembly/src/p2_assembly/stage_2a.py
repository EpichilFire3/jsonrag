"""Stage 2a: the card's 36 cells (6 reference policies x 6 serialisations) measured on every W-BIG operation and every
W-GURU gold operation with no LLM call (the P2-assembly spec, requirements 6 to 8, 31, 40, 46 and 55).

`python -m p2_assembly.stage_2a [--documents NAME ...] [--output DIR]`: with --documents only those documents are
measured, and with no --output nothing is written."""

import argparse
import json
from collections import defaultdict
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Literal, NamedTuple, get_args

import numpy as np
from pydantic import JsonValue
from tokenizers import Tokenizer

from jsonrag.contracts import UnitGraph
from jsonrag.loader import load
from jsonrag.openapi import NAME_MAPS, OpenApiAdapter
from jsonrag_eval.queries import Workload, load_queries
from p1_retrieval.chunkers import count_o200k_tokens
from p1_retrieval.partitions import copy_inherited
from p1_retrieval.run import CORPUS, find_main_checkout
from p2_assembly.operation import BUDGETS, Policy, find_operation, measure_references, render_operation
from p2_assembly.serialisations import Serialisation
from p2_assembly.stage_limits import StageLimits, StageStopped

# Each model's own tokenizer, at the revision measured; o200k_base decides and is counted by the render itself.
TOKENIZERS = {
    "deepseek-v4.1-flash": ("deepseek-ai/DeepSeek-V4.1-Flash", "314113f8a7dadb388215396ba5fbee2c610a04d6"),
    "gemma-4-31b": ("google/gemma-4-31b-it", "842da3794eaa0b77d5f08bae87a17459d91ff475"),
    "gpt-oss-20b": ("openai/gpt-oss-20b", "6cee5e81ee83917806bbde320786a8fb61efebee"),
}
COUNTED = ("o200k_base", *TOKENIZERS)
WORKLOADS: tuple[Workload, ...] = ("w-big", "w-guru")
POLICIES: tuple[Policy, ...] = get_args(Policy)
Status = Literal["complete", "budget", "stalled"]
PROGRESS_EVERY = 100  # operations between progress lines


class Cell(NamedTuple):
    """One operation rendered in one cell. `tokens` is None for a render with no text (over the node cap, or a
    library failure), which fits no budget and joins no token statistic."""

    workload: Workload
    policy: Policy
    serialisation: Serialisation
    tokens: Mapping[str, int] | None
    is_round_trip: bool | None
    coverage: float | None  # None when the operation's parameters, body and 2xx responses reach no component


class Excluded(NamedTuple):
    workload: Workload
    document: str
    operation: str
    policy: Policy
    reason: Literal["over the node cap", "library failure"]
    error: str


class Stage2aResult(NamedTuple):
    status: Status
    stage: str  # what was running when the stage was stopped, empty when complete
    tables: Mapping[str, str]


class _Shares:
    def __init__(self) -> None:
        self.operations = 0
        self.same_text = 0
        self.extension_tokens = 0
        self.total_tokens = 0


class _Counter:
    """Counts a text under every tokenizer, the three models' loaded on first use."""

    def __init__(self) -> None:
        self.tokenizers: dict[str, Tokenizer] = {}

    def count_others(self, text: str) -> dict[str, int]:
        if not self.tokenizers:
            self.tokenizers = {
                name: Tokenizer.from_pretrained(repo, revision=revision)
                for name, (repo, revision) in TOKENIZERS.items()
            }
        return {
            name: len(tokenizer.encode(text, add_special_tokens=False).ids)
            for name, tokenizer in self.tokenizers.items()
        }


def _extension_members(node: JsonValue, is_name_map: bool = False) -> Iterator[tuple[str, JsonValue]]:
    """The outermost `x-` members, by the rule a reference is read under: a key in a name-map mapping is a name."""
    if isinstance(node, list):
        for item in node:
            yield from _extension_members(item)
    elif isinstance(node, dict):
        for key, value in node.items():
            if key.startswith("x-") and not is_name_map:
                yield key, value
            else:
                yield from _extension_members(value, key in NAME_MAPS and not is_name_map)


def _operations(graph: UnitGraph, gold: Sequence[tuple[str, str]] | None) -> list[str]:
    """Every operation's id, or the ids of the (method, path) pairs given, found by their display name."""
    operations = {unit.display_name: unit.id for unit in graph.units if unit.type == "operation"}
    if gold is None:
        return list(operations.values())
    return [operations[f"{method} {path}"] for method, path in gold]


def _documents(
    workload: Workload, root: Path, only: Collection[str] | None
) -> Iterator[tuple[str, UnitGraph, list[str]]]:
    """Each document the stage measures, with its graph and the ids of the operations it measures there: W-BIG's every
    operation, W-GURU's gold operations (the gold labels, not their equivalents)."""
    queries = load_queries(workload, root)
    gold: dict[str, dict[tuple[str, str], None]] = defaultdict(dict)
    for query in sorted(queries, key=lambda q: q.id):
        for op in query.gold:
            gold[query.doc][(op.method, op.path)] = None
    for document in sorted(gold):
        if only is not None and document not in only:
            continue
        source = load(root / workload, document)
        graph = OpenApiAdapter(root / workload).build(source.document, source.uri, source.sha256)
        yield document, graph, _operations(graph, None if workload == "w-big" else list(gold[document]))


def _tsv(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    return "\n".join("\t".join(str(field) for field in line) for line in (header, *rows)) + "\n"


class Measurements:
    """What the stage has measured so far; its tables are written from whatever it holds when it ends."""

    def __init__(self, counter: _Counter) -> None:
        self.counter = counter
        self.cells: list[Cell] = []
        self.excluded: list[Excluded] = []
        self.shares: dict[Workload, _Shares] = {workload: _Shares() for workload in WORKLOADS}
        self.operations = 0

    def measure(
        self, workload: Workload, document: str, graph: UnitGraph, operation_id: str, progress: Callable[[str], None]
    ) -> None:
        operation = find_operation(graph, operation_id)
        name = operation.display_name
        references = measure_references(graph, operation_id)
        shares = self.shares[workload]
        for policy in POLICIES:
            progress(f"2a {workload}/{document} {name} {policy}")
            renders = render_operation(graph, operation_id, policy)
            for serialisation, render in renders.items():
                if render.tokens is None:
                    self.cells.append(Cell(workload, policy, serialisation, None, None, None))
                    continue
                coverage = (
                    len(render.inlined & references.reachable) / len(references.reachable)
                    if references.reachable
                    else None
                )
                tokens = {"o200k_base": render.tokens, **self.counter.count_others(render.text)}
                self.cells.append(Cell(workload, policy, serialisation, tokens, render.is_round_trip, coverage))
            first = next(iter(renders.values()))
            if first.is_over_cap or first.library_failure:
                reason = "library failure" if first.library_failure else "over the node cap"
                self.excluded.append(Excluded(workload, document, name, policy, reason, first.library_failure or ""))
            minified = renders["minified"].tokens
            if policy == "pointers" and minified is not None:
                # Both sides of the share are minified o200k_base tokens: the `x-` members are counted as minified JSON.
                node = copy_inherited(operation, graph)
                shares.total_tokens += minified
                shares.extension_tokens += sum(
                    count_o200k_tokens(
                        f"{json.dumps(key)}:{json.dumps(value, separators=(',', ':'), ensure_ascii=False)}"
                    )
                    for key, value in _extension_members(node)
                )
        shares.operations += 1
        shares.same_text += references.is_cycles_only_same
        self.operations += 1

    def cell_table(self) -> str:
        groups: dict[tuple[Workload, Policy, Serialisation], list[Cell]] = defaultdict(list)
        for cell in self.cells:
            groups[cell.workload, cell.policy, cell.serialisation].append(cell)
        header = ["workload", "policy", "serialisation", "operations", "excluded"]
        header += [f"{stat}_{name}" for name in COUNTED for stat in ("median", "p95", "max")]
        header += [f"fit_{budget // 1000}k" for budget in BUDGETS.values()]
        header += ["round_trip_share", "coverage_mean"]
        rows = []
        for (workload, policy, serialisation), cells in sorted(groups.items()):
            measured = [cell for cell in cells if cell.tokens is not None]
            row: list[object] = [workload, policy, serialisation, len(cells), len(cells) - len(measured)]
            for name in COUNTED:
                counts = [cell.tokens[name] for cell in measured if cell.tokens]
                row += [f"{stat:.0f}" if stat is not None else "" for stat in _summary(counts)]
            o200k = [cell.tokens["o200k_base"] for cell in measured if cell.tokens]
            row += [f"{sum(count <= budget for count in o200k) / len(cells):.4f}" for budget in BUDGETS.values()]
            row.append(
                f"{sum(cell.is_round_trip is True for cell in measured) / len(measured):.4f}" if measured else ""
            )
            coverages = [cell.coverage for cell in measured if cell.coverage is not None]
            row.append(f"{sum(coverages) / len(coverages):.4f}" if coverages else "")
            rows.append(row)
        return _tsv(header, rows)

    def share_table(self) -> str:
        rows = [
            [
                workload,
                shares.operations,
                f"{shares.extension_tokens / shares.total_tokens:.4f}" if shares.total_tokens else "",
                f"{shares.same_text / shares.operations:.4f}" if shares.operations else "",
            ]
            for workload, shares in self.shares.items()
        ]
        return _tsv(
            ["workload", "operations", "extension_token_share", "once_per_operation_equals_cycles_only_share"], rows
        )

    def excluded_table(self) -> str:
        return _tsv(["workload", "document", "operation", "policy", "reason", "error"], self.excluded)


def _summary(counts: Sequence[int]) -> tuple[float, float, float] | tuple[None, None, None]:
    """Median, p95 and maximum; None for each when nothing was measured, written as an empty field."""
    if not counts:
        return None, None, None
    median, p95 = np.percentile(counts, [50, 95])
    return float(median), float(p95), float(max(counts))


def run_stage_2a(
    documents: Collection[str] | None = None,
    limits: StageLimits | None = None,
    report: Callable[[str], None] = print,
    root: Path | None = None,
) -> Stage2aResult:
    """Measure every cell. The stage stops when its wall-clock budget runs out or it stalls, and then its tables hold
    what was measured and its result names the step that was running."""
    root = root or find_main_checkout() / CORPUS
    measurements = Measurements(_Counter())
    limits = limits or StageLimits()
    status: Status = "complete"
    running = ""
    try:
        with limits:
            for workload in WORKLOADS:
                for document, graph, operations in _documents(workload, root, documents):
                    report(f"2a {workload}/{document}: {len(operations)} operations")
                    for operation in operations:
                        measurements.measure(workload, document, graph, operation, limits.progress)
                        if measurements.operations % PROGRESS_EVERY == 0:
                            report(f"2a {measurements.operations} operations measured")
    except StageStopped as stopped:
        status = stopped.reason
        running = stopped.stage
        report(f"2a stopped ({status}) while running {running}")
    tables = {
        "stage_2a_cells": measurements.cell_table(),
        "stage_2a_shares": measurements.share_table(),
        "stage_2a_excluded": measurements.excluded_table(),
        "stage_2a_status": _tsv(
            ["status", "stage_running", "operations_measured"], [[status, running, measurements.operations]]
        ),
    }
    return Stage2aResult(status, running, tables)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m p2_assembly.stage_2a", description="Run stage 2a of the P2 card.")
    parser.add_argument("--documents", nargs="+", help="measure only these documents (a scratch subset)")
    parser.add_argument("--output", type=Path, help="write the tables here; without it nothing is written")
    arguments = parser.parse_args(argv)
    result = run_stage_2a(arguments.documents, report=lambda line: print(line, flush=True))
    print(result.tables["stage_2a_cells"], end="")
    if arguments.output is not None:
        arguments.output.mkdir(parents=True, exist_ok=True)
        for name, table in result.tables.items():
            (arguments.output / f"{name}.tsv").write_text(table)


if __name__ == "__main__":
    main()
