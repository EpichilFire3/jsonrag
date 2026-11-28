"""Stage 3a, no LLM (the P3-agent spec, requirements 12 to 14): the visibility of gold operations and gold fields in
lists under each list budget and division rule, the choice of one pair, and the retrieval core's and
multi-view.none.hybrid's recall@10 (W-SOC, and the core on the P3 tasks).

Ranking is injected, so the stage runs on a fixture index with no embedding call. The missing 3-large vectors are
embedded before it by `fill_after_drift_check`, only once the drift check has passed (requirement 42)."""

import json
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import numpy as np
import tiktoken

from jsonrag.contracts import Frozen, UnitGraph
from jsonrag.embedding_cache import EmbeddingCache
from jsonrag.protocols import Embedder
from jsonrag.provisional import Ranked
from jsonrag.run_start import check_drift
from jsonrag_eval.queries import Query, Workload
from jsonrag_eval.scoring import operation_root, score
from p1_retrieval.contracts import Cell
from p1_retrieval.indexes import Build, Embeddings, Piece, Scope
from p1_retrieval.measures import Answer, answer
from p1_retrieval.retrievers import RetrieverLevel
from p2_assembly.operation import is_field_visible
from p2_assembly.tsv import format_tsv
from p3_agent.lists import LIST_BUDGETS, RULES, Entry, K, Rule, build_list
from p3_agent.spec_card import is_cut_past_tags

CORE = Cell(partition="operation", embedded_text="multi-view", breadcrumb="none", retriever="dense", filter="off")
HYBRID = Cell(partition="operation", embedded_text="multi-view", breadcrumb="none", retriever="hybrid", filter="off")
DECIDING: tuple[Workload, ...] = ("w-guru", "w-big")
MARGIN = 0.03  # 3 points
CLIP_ENCODING = tiktoken.get_encoding("cl100k_base")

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
    cards_cut_past_tags: int = 0  # spec cards that needed a cut beyond their tags (criterion 4)


def count_visible_gold(graph: UnitGraph, query: Query, entries: Sequence[Entry]) -> tuple[int, bool | None]:
    """Gold operations rendered in full in the list (a stub is not), and whether the gold field is visible in the render
    of one of the query's gold operations; None when the query has no gold field."""
    rendered = {entry.operation: entry.render for entry in entries if entry.render is not None}
    ids = [{f"{op.file}#{operation_root(op)}" for op in gold.operations} for gold in query.gold]
    shown = sum(bool(found & rendered.keys()) for found in ids)
    if query.gold_pointer is None:
        return shown, None
    pointer = query.gold_pointer
    return shown, any(
        is_field_visible(graph, op, rendered[op], pointer) for found in ids for op in found & rendered.keys()
    )


def measure_visibility(tasks: Sequence[Query], graph_for: GraphFor, rank: Ranker) -> list[Visibility]:
    """Per workload, budget and rule: gold operations rendered over all gold operations, gold fields visible over the
    queries that have one."""
    totals: dict[tuple[Workload, int, Rule], list[int]] = defaultdict(lambda: [0, 0, 0, 0, 0])
    for query in tasks:
        graph, ranking = graph_for(query.doc), rank(query)
        for budget in LIST_BUDGETS:
            for rule in RULES:
                shown, field = count_visible_gold(graph, query, build_list(graph, ranking, budget, rule))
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
    scope's index built on first use. `prepare` is the one step that embeds, and `fill_after_drift_check` calls it only
    after the drift check passes (requirement 42); ranking a query it did not prepare finds no vector and fails rather
    than embedding."""

    def __init__(self, cell: Cell, embedder: Embedder, cache: EmbeddingCache, graph_for: GraphFor) -> None:
        self.cell = cell
        self.graph_for = graph_for
        self.vectors = Embeddings(embedder, cache, clip=self._clip)
        self._limit = embedder.input_limit
        self._scopes: dict[tuple[str, ...], Scope] = {}

    def _clip(self, text: str) -> str:
        """The text cut to the model's input limit in cl100k_base tokens, as P1's re-check cut it (run.py)."""
        ids = CLIP_ENCODING.encode(text, disallowed_special=())
        # A decoded cut can re-encode longer than the cut, so it backs off until the text is within the limit.
        clipped, cut = text, self._limit
        while len(CLIP_ENCODING.encode(clipped, disallowed_special=())) > self._limit:
            clipped, cut = CLIP_ENCODING.decode(ids[:cut]), max(cut - 8, 0)
        return clipped

    def find_scope(self, query: Query) -> Scope:
        return self.scope_of(query.scope)

    def scope_of(self, files: tuple[str, ...]) -> Scope:
        if files not in self._scopes:
            pieces = [Piece(Build.of(self.cell), self.graph_for(file), 0) for file in files]
            self._scopes[files] = Scope(pieces)
        return self._scopes[files]

    def prepare(self, queries: Sequence[Query]) -> None:
        for query in queries:
            pieces = self.find_scope(query).pieces
            self.vectors.fill([text for piece in pieces for entry in piece.texts for text in entry], "document")
        self.vectors.fill([query.text for query in queries], "query")

    def find_answer(self, query: Query) -> Answer:
        return answer(self.cell, self.find_scope(query), [query], self.vectors.view(None))[0]

    def rank(self, query: Query) -> list[str]:
        scope = self.find_scope(query)
        return [scope.segments[scope.hits.index(hit)].units[0] for hit in self.find_answer(query).hits[:K]]

    def rank_text(
        self, scope: Scope, level: RetrieverLevel, query: str, limit: int, candidates: Sequence[int]
    ) -> list[Ranked]:
        """The best `limit` of the candidates for a free-text query the model wrote. Such a query cannot be prepared
        ahead, so a dense ranking embeds the scope and the query here; the run's drift check has passed before any
        agent task runs (requirement 42), so this embeds into a checked cache."""
        if level == "dense":
            self.vectors.fill([text for piece in scope.pieces for entry in piece.texts for text in entry], "document")
            self.vectors.fill([query], "query")
        return scope.search(level, self.vectors.view(None)).retrieve(
            query, limit, candidates=candidates, explicit=(), extracted=()
        )

    def recall_at_10(self, workload: Workload, queries: Sequence[Query]) -> Recall:
        scores = [score(query, self.find_answer(query).hits, (K,)).recall[K] for query in queries]
        return Recall(workload=workload, cell=self.cell.id, queries=len(queries), recall_at_10=float(np.mean(scores)))


def fill_after_drift_check(
    embedder: Embedder,
    cache: EmbeddingCache,
    drift_texts: Sequence[str],
    retrievals: Sequence[Retrieval],
    queries: Sequence[Query],
) -> None:
    """Run start 3 and 4: the drift check re-embeds `drift_texts` (draw_drift_texts' sample, cached as documents), and
    only when it passes does each retrieval embed what `queries` still lack. The retrievals share `embedder` and
    `cache`, so one check covers them all; a failed check raises and nothing is embedded into a cache whose model
    moved."""
    check_drift(embedder, cache, drift_texts, "document")
    for retrieval in retrievals:
        retrieval.prepare(queries)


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
    docs = {query.doc for query in tasks}
    result = Stage3a(
        visibility=tuple(visibility),
        choice=choose(visibility),
        recalls=tuple(recalls),
        cards_cut_past_tags=len({doc for doc in docs if is_cut_past_tags(graph_for(doc))}),
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "stage_3a.json").write_text(json.dumps(result.model_dump(), indent=2) + "\n")
    header = ["workload", "budget", "rule", "tasks", "field_tasks", "gold_operations_rendered", "gold_fields_visible"]
    rows = [
        [v.workload, v.budget, v.rule, v.tasks, v.field_tasks, f"{v.operations:.4f}", f"{v.fields:.4f}"]
        for v in visibility
    ]
    (out / "visibility.tsv").write_text(format_tsv(header, rows))
    return result
