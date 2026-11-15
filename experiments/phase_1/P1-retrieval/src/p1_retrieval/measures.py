"""One cell's retrieval over a query scope, and the card's measures of it: the per-query rows the analysis reads and
the per-cell summary the decision rule reads."""

from collections.abc import Mapping, Sequence
from typing import NamedTuple

import numpy as np

from jsonrag.contracts import Hit
from jsonrag.protocols import Embedder
from jsonrag_eval.queries import Query, Workload
from jsonrag_eval.scoring import Strata, report, score
from p1_retrieval.contracts import Cell, CellSummary, Check, PerQueryRow, Stage
from p1_retrieval.indexes import Piece, Scope
from p1_retrieval.partitions import expand_components

KS = (5, 10, 20)
INJECTED_AT = 10
_INDEXES = {"bm25-default": 1, "bm25-ident": 1, "dense": 1, "hybrid": 2}


class Answer(NamedTuple):
    """One query retrieved under one cell."""

    query: Query
    hits: tuple[Hit, ...]
    injected: int
    latency: float
    is_rerun: bool | None
    is_false_negative: bool | None
    is_returned_valid: bool


def answer(cell: Cell, scope: Scope, queries: Sequence[Query], embedder: Embedder) -> list[Answer]:
    """Each query's top max(KS) hits from the scope. Under F on the filter picks the candidates first and the retriever
    gets no constraint. operation+component ranks every candidate, so expansion reads each referrer's own score from
    the whole ranking and cuts at k itself (ruling R22h)."""
    retriever = scope.search(cell.retriever, embedder)
    everything = tuple(range(len(scope.hits)))
    expands = cell.partition == "operation+component"
    answers = []
    for query in queries:
        selection = scope.filter().select(query.text) if cell.filter == "on" else None
        candidates = everything if selection is None else selection.candidates
        depth = len(candidates) if expands else max(KS)
        ranked = retriever.retrieve(query.text, depth, candidates=candidates, explicit=(), extracted=())
        if expands:
            positions = expand_components(ranked, scope.segments, scope.referrers, candidates, max(KS))
        else:
            positions = [hit.position for hit in ranked]
        admitted = set(candidates)
        answers.append(
            Answer(
                query=query,
                hits=tuple(scope.hits[p] for p in positions),
                injected=sum(scope.tokens[p] for p in positions[:INJECTED_AT]),
                latency=retriever.latencies[-1],
                is_rerun=None if selection is None else selection.is_rerun,
                is_false_negative=None if selection is None else _is_false_negative(query, scope, admitted),
                is_returned_valid=len(set(positions)) == len(positions) and admitted.issuperset(positions),
            )
        )
    return answers


def _is_false_negative(query: Query, scope: Scope, candidates: set[int]) -> bool:
    """Ruling R23: some gold operation is outside the candidates after the rerun rule, and none of its listed
    equivalents is in them. A query the filter did not narrow keeps every candidate, so never counts."""
    if len(candidates) == len(scope.hits):
        return False
    return any(not any(scope.find(operation) & candidates for operation in gold.operations) for gold in query.gold)


def write_rows(
    cell: Cell,
    answers: Sequence[Answer],
    *,
    model: str,
    condition: str,
    operations: Mapping[str, int],
) -> list[PerQueryRow]:
    """The per-query rows; hit@10 is any gold operation in the top 10, as phase 0 scored it. operations counts the
    operations of each query's own document, as queries.jsonl names it."""
    return [
        PerQueryRow(
            partition=cell.partition,
            embedded_text=cell.embedded_text,
            breadcrumb=cell.breadcrumb,
            retriever=cell.retriever,
            filter=cell.filter,
            embedding_model=model,
            condition=condition,
            workload=a.query.workload,
            document=a.query.doc,
            doc_ops=operations[a.query.doc],
            query_id=a.query.id,
            style=a.query.style,
            author=a.query.author,
            hit_at_10=score(a.query, a.hits, KS).recall[10] > 0,
        )
        for a in answers
    ]


def summarize(
    cell: Cell,
    answers: Sequence[Answer],
    pieces: Sequence[Piece],
    *,
    embedder: Embedder,
    stage: Stage,
    workload: Workload,
    condition: str,
    is_decisive: bool,
    strata: Mapping[str, Strata],
) -> CellSummary:
    """The cell's measures over these queries; pieces are the cuts of the documents they searched, embedder the
    model whose truncation is counted. The correctness checks are the pieces' plus every returned id existing."""
    p50, p95 = np.percentile([a.latency for a in answers], [50, 95])
    is_filtered = cell.filter == "on"
    false_negatives = sum(bool(a.is_false_negative) for a in answers)
    tallies: dict[str, tuple[int, int, str]] = {}
    for piece in pieces:
        for name, tally in piece.checks.items():
            failed, total, example = tallies.get(name, (0, 0, ""))
            tallies[name] = (failed + tally.failed, total + tally.total, example or tally.example)
    invalid = [a.query.id for a in answers if not a.is_returned_valid]
    tallies["every returned id exists"] = (len(invalid), len(answers), invalid[0] if invalid else "")
    checks = tuple(
        Check(name=name, has_passed=failed == 0, detail=f"{failed} of {total}, first {example}" if failed else "")
        for name, (failed, total, example) in tallies.items()
    )
    truncated = None
    if cell.retriever in ("dense", "hybrid"):
        counts = [piece.count_truncated(embedder) for piece in pieces]
        truncated = sum(over for over, _ in counts) / sum(total for _, total in counts)
    is_chunked = cell.partition in ("window-512", "recursive-json")
    return CellSummary(
        cell=cell,
        embedding_model=embedder.model,
        stage=stage,
        workload=workload,
        condition=condition,
        is_decisive=is_decisive,
        breakdowns=tuple(report([(strata[a.query.id], score(a.query, a.hits, KS)) for a in answers])),
        injected_tokens=float(np.mean([a.injected for a in answers])),
        latency_p50=float(p50),
        latency_p95=float(p95),
        filter_false_negative_rate=false_negatives / len(answers) if is_filtered else None,
        reruns=sum(bool(a.is_rerun) for a in answers) if is_filtered else None,
        checks=checks,
        indexes=_INDEXES[cell.retriever],
        segments=sum(len(piece.hits) for piece in pieces),
        truncated_share=truncated,
        window=pieces[0].window if is_chunked else None,
        oversized=sum(piece.oversized or 0 for piece in pieces) if cell.partition == "recursive-json" else None,
    )
