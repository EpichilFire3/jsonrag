"""Stage 3a, no LLM (the P3-agent spec, requirements 12 to 14): the visibility of gold operations and gold fields in
lists under each list budget and division rule, the choice of one pair, and the retrieval core's and
multi-view.none.hybrid's recall@10 (W-SOC, and the core on the P3 tasks).

Ranking is injected, so the stage runs on a fixture index with no embedding call. Embedding the missing 3-large vectors
is the ranker's fill, which the run start performs after the drift check (requirement 42)."""

import json
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

import numpy as np

from jsonrag.contracts import Frozen, UnitGraph
from jsonrag.embedding_cache import EmbeddingCache
from jsonrag.protocols import Embedder
from jsonrag_eval.queries import GoldOp, Query, Workload
from jsonrag_eval.scoring import score
from p1_retrieval.contracts import Cell
from p1_retrieval.indexes import Build, Embeddings, Piece, Scope
from p2_assembly.operation import is_field_visible
from p2_assembly.tsv import format_tsv
from p3_agent.lists import LIST_BUDGETS, RULES, Entry, K, Rule, build_list

CORE = Cell(partition="operation", embedded_text="multi-view", breadcrumb="none", retriever="dense", filter="off")
HYBRID = Cell(partition="operation", embedded_text="multi-view", breadcrumb="none", retriever="hybrid", filter="off")
DECIDING: tuple[Workload, ...] = ("w-guru", "w-big")
MARGIN = 0.03  # 3 points

Ranker = Callable[[Query], Sequence[str]]
GraphFor = Callable[[str], UnitGraph]


class Visibility(Frozen):
    workload: Workload
    budget: int
    rule: Rule
    operations: float
    fields: float
    tasks: int
    field_tasks: int


class Choice(Frozen):
    budget: int
    rule: Rule


class Recall(Frozen):
    workload: Workload
    cell: str
    queries: int
    recall_at_10: float


class Stage3a(Frozen):
    visibility: tuple[Visibility, ...]
    choice: Choice
    recalls: tuple[Recall, ...]


class Rates(NamedTuple):
    operations: float
    fields: float


def _gold_ids(graph: UnitGraph, gold: GoldOp) -> set[str]:
    names = {f"{method} {path}" for method, path in ((gold.method, gold.path), *gold.equivalents)}
    return {unit.id for unit in graph.units if unit.type == "operation" and unit.display_name in names}


def visible_gold(graph: UnitGraph, query: Query, entries: Sequence[Entry]) -> tuple[int, bool | None]:
    """Gold operations rendered in full in the list (a stub is not), and whether the gold field is visible in the render
    of one of the query's gold operations; None when the query has no gold field."""
    rendered = {entry.operation: entry for entry in entries if entry.render is not None}
    ids = [_gold_ids(graph, gold) for gold in query.gold]
    shown = sum(bool(found & rendered.keys()) for found in ids)
    if query.gold_pointer is None:
        return shown, None
    pointer = query.gold_pointer
    return shown, any(
        is_field_visible(graph, op, entry.render, pointer)
        for found in ids
        for op in found & rendered.keys()
        if (entry := rendered[op]).render is not None
    )


def measure_visibility(
    tasks: Sequence[Query], graph_for: GraphFor, rank: Ranker, budgets: Sequence[int] = LIST_BUDGETS
) -> list[Visibility]:
    """Per workload, budget and rule: gold operations rendered over all gold operations, gold fields visible over the
    queries that have one."""
    totals: dict[tuple[Workload, int, Rule], list[int]] = defaultdict(lambda: [0, 0, 0, 0, 0])
    for query in tasks:
        graph, ranking = graph_for(query.doc), rank(query)
        for budget in budgets:
            for rule in RULES:
                shown, field = visible_gold(graph, query, build_list(graph, ranking, budget, rule))
                total = totals[query.workload, budget, rule]
                total[:] = [
                    total[0] + shown,
                    total[1] + len(query.gold),
                    total[2] + bool(field),
                    total[3] + (field is not None),
                    total[4] + 1,
                ]
    return [
        Visibility(
            workload=workload,
            budget=budget,
            rule=rule,
            operations=shown / golds,
            fields=fields / field_tasks if field_tasks else 0.0,
            tasks=n,
            field_tasks=field_tasks,
        )
        for (workload, budget, rule), (shown, golds, fields, field_tasks, n) in sorted(totals.items())
    ]


def choose(visibility: Sequence[Visibility]) -> Choice:
    """The smallest list budget that qualifies on both W-GURU and W-BIG, rank-greedy when both rules do. A pair
    qualifies on a workload when both its rates are within MARGIN of the best pair's there; the best pair is the one
    with the highest sum of the two rates, the smaller budget and rank-greedy first on a tie."""
    best: dict[Workload, Visibility] = {}
    for row in sorted(visibility, key=lambda r: (r.budget, r.rule != "rank-greedy")):
        if row.workload in DECIDING and (
            row.workload not in best
            or row.operations + row.fields > best[row.workload].operations + best[row.workload].fields
        ):
            best[row.workload] = row
    if set(best) != set(DECIDING):
        raise ValueError(f"stage 3a needs tasks on {DECIDING}; it has them on {sorted(best)}")

    def qualifies(row: Visibility) -> bool:
        top = best[row.workload]
        return row.operations >= top.operations - MARGIN and row.fields >= top.fields - MARGIN

    pairs: dict[tuple[int, Rule], int] = defaultdict(int)
    for row in visibility:
        if row.workload in DECIDING and qualifies(row):
            pairs[row.budget, row.rule] += 1
    for budget in sorted({budget for budget, _ in pairs}):
        held = [rule for rule in RULES if pairs.get((budget, rule)) == len(DECIDING)]
        if held:
            return Choice(budget=budget, rule=held[0])
    raise ValueError("no list budget qualifies")  # unreachable while the best pair qualifies on its own workload


class Retrieval:
    """One cell's ranking of a query's own scope under one embedder's vectors, exact cosine (or the cell's hybrid), a
    scope's index built on first use. Filling the vectors the cache lacks is `prepare`'s one paid step."""

    def __init__(self, cell: Cell, embedder: Embedder, cache: EmbeddingCache, graph_for: GraphFor) -> None:
        self.cell = cell
        self.graph_for = graph_for
        self.vectors = Embeddings(embedder, cache)
        self._scopes: dict[tuple[str, ...], Scope] = {}

    def scope(self, query: Query) -> Scope:
        if query.scope not in self._scopes:
            pieces = [Piece(Build.of(self.cell), self.graph_for(file), 0) for file in query.scope]
            self.vectors.fill([text for piece in pieces for entry in piece.texts for text in entry], "document")
            self._scopes[query.scope] = Scope(pieces)
        return self._scopes[query.scope]

    def prepare(self, queries: Sequence[Query]) -> None:
        for query in queries:
            self.scope(query)
        self.vectors.fill([query.text for query in queries], "query")

    def hits(self, query: Query, depth: int = K) -> tuple[Scope, list[int]]:
        scope = self.scope(query)
        self.vectors.fill([query.text], "query")
        ranked = scope.search(self.cell.retriever, self.vectors.view(None)).retrieve(
            query.text, depth, candidates=range(len(scope.hits)), explicit=(), extracted=()
        )
        return scope, [hit.position for hit in ranked]

    def rank(self, query: Query) -> list[str]:
        scope, positions = self.hits(query)
        return [scope.segments[p].units[0] for p in positions]

    def recall_at_10(self, workload: Workload, queries: Sequence[Query]) -> Recall:
        scores = []
        for query in queries:
            scope, positions = self.hits(query)
            scores.append(score(query, [scope.hits[p] for p in positions], (K,)).recall[K])
        return Recall(workload=workload, cell=self.cell.id, queries=len(queries), recall_at_10=float(np.mean(scores)))


def run_stage_3a(
    tasks: Sequence[Query],
    soc_queries: Sequence[Query],
    graph_for: GraphFor,
    core: Retrieval,
    hybrid: Retrieval,
    out: Path,
) -> Stage3a:
    """Measures, chooses and writes `stage_3a.json` and `visibility.tsv` under `out` (requirement 38). `core` and
    `hybrid` are the same index built under the retrieval core and multi-view.none.hybrid."""
    visibility = measure_visibility(tasks, graph_for, core.rank)
    by_workload: Mapping[Workload, list[Query]] = defaultdict(list)
    for query in tasks:
        by_workload[query.workload].append(query)
    recalls = [core.recall_at_10(workload, queries) for workload, queries in sorted(by_workload.items())]
    recalls += [core.recall_at_10("w-soc", soc_queries), hybrid.recall_at_10("w-soc", soc_queries)]
    result = Stage3a(visibility=tuple(visibility), choice=choose(visibility), recalls=tuple(recalls))
    out.mkdir(parents=True, exist_ok=True)
    (out / "stage_3a.json").write_text(json.dumps(result.model_dump(), indent=2) + "\n")
    header = ["workload", "budget", "rule", "tasks", "field_tasks", "gold_operations_rendered", "gold_fields_visible"]
    rows = [
        [v.workload, v.budget, v.rule, v.tasks, v.field_tasks, f"{v.operations:.4f}", f"{v.fields:.4f}"]
        for v in visibility
    ]
    (out / "visibility.tsv").write_text(format_tsv(header, rows))
    return result
