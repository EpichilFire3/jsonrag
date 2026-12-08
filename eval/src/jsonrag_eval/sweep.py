"""The retrieval sweep: every question that has retrieval gold, under every rung and setting, scored on whether every gold
field reached the context and on the fraction that did.

A question is swept in its scope: the documents it asks about, which for a question naming a directory (W-SOC's
domains) are the files under it. The standard pipeline runs four chunkers at two sizes under three rankings; the recipe
pipeline and full jsonrag run under the same three rankings; each context is assembled at budgets of 2,000, 4,000 and
8,000 tokens and, for the first two rungs, top-k of 5, 10 and 20.

The sweep scores; `sweep_choice` chooses on the tuning rows alone; the held-out run takes the choice as given.
"""

from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Literal

from jsonrag.contracts import Frozen
from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.protocols import Embedder
from jsonrag.retriever import Retriever
from jsonrag_eval.question_sets import Format, Kind, SplitQuestion, reader_under
from jsonrag_eval.sweep_chunkers import CHUNK_SIZES, CHUNKERS, Chunker, Piece
from jsonrag_eval.sweep_rungs import (
    PRODUCT_RANKING,
    RANKINGS,
    BudgetRefused,
    ClassFor,
    Documents,
    Pool,
    Ranking,
    RungUnavailable,
    assemble,
    jsonrag_context,
    open_retriever,
    recipe_pool,
    standard_pool,
)
from jsonrag_eval.sweep_scoring import score_context

BUDGETS = (2_000, 4_000, 8_000)
KEPT_SCOPES = 2
TOP_KS = (5, 10, 20)
Rung = Literal["standard", "recipe", "jsonrag"]
RUNGS: tuple[Rung, ...] = ("standard", "recipe", "jsonrag")


class Pipeline(Frozen):
    """A standard pipeline: a chunker at a size under a ranking. Top-k is chosen beside it, not part of the cut."""

    chunker: Chunker
    size: int
    ranking: Ranking


STANDARD_PIPELINES = tuple(
    Pipeline(chunker=chunker, size=size, ranking=ranking)
    for chunker in CHUNKERS
    for size in CHUNK_SIZES
    for ranking in RANKINGS
)


class Selection(Frozen):
    """What a sweep runs: the standard pipelines, and whether the recipe pipeline and full jsonrag run. The embedder check
    runs a narrower one than the sweep."""

    standard: tuple[Pipeline, ...] = STANDARD_PIPELINES
    has_recipe: bool = True
    has_jsonrag: bool = True


class Row(Frozen):
    """One question under one setting. `chunker`, `size` and `k` are null where the rung has none (the recipe pipeline cuts
    by unit, full jsonrag fixes its own k). A row with a `note` and no score is a rung that could not be built."""

    question: str
    format: Format
    kind: Kind
    split: Literal["tuning", "held_out"]
    rung: Rung
    chunker: Chunker | None
    size: int | None
    ranking: Ranking
    budget: int
    k: int | None
    every_field: bool | None
    fraction: float | None
    note: str | None = None


FULL_SELECTION = Selection()


def make_row(
    question: SplitQuestion,
    rung: Rung,
    pipeline: Pipeline | None,
    ranking: Ranking,
    budget: int,
    k: int | None,
    context: list[Piece] | None = None,
    note: str | None = None,
) -> Row:
    """The question's row: scored when a context is given, a failed rung (with its note) when none is."""
    arrival = None if context is None else score_context(question.gold, context)
    return Row(
        question=question.id,
        format=question.format,
        kind=question.kind,
        split=question.split,
        rung=rung,
        chunker=pipeline.chunker if pipeline else None,
        size=pipeline.size if pipeline else None,
        ranking=ranking,
        budget=budget,
        k=k,
        every_field=arrival.every_field if arrival else None,
        fraction=arrival.fraction if arrival else None,
        note=note,
    )


def scope_names(question: SplitQuestion, root: Path) -> list[str]:
    """The documents the question asks about: its own, or the files under the directory it names."""
    named = root / question.document
    if named.is_dir():
        return sorted(
            p.relative_to(root).as_posix() for p in named.rglob("*") if p.suffix in (".json", ".yaml", ".yml")
        )
    return [question.document]


class Sweeper:
    """Sweeps questions over documents under `root`. Pools and retrievers are kept per scope, so a scope's questions share
    one cut and one index. `class_for` gives the retriever class of a document's format; one that raises RungUnavailable
    leaves the recipe and jsonrag rungs of that scope recorded as failed."""

    def __init__(self, root: Path, class_for: ClassFor, embedder: Embedder, cache_directory: Path) -> None:
        self._root = root
        self._class_for = class_for
        self._embedder = embedder
        self._cache_directory = cache_directory
        self._cache = FileEmbeddingCache(cache_directory)
        self._read = reader_under(root)
        self._pools: dict[tuple[tuple[str, ...], str, int | None], Pool] = {}
        self._retrievers: dict[tuple[tuple[str, ...], Ranking], Retriever] = {}
        self._scopes: list[tuple[str, ...]] = []

    def _hold(self, scope: tuple[str, ...]) -> None:
        """Keeps the pools and retrievers of the KEPT_SCOPES scopes used last and drops the rest: each product retriever
        opens its own vector cache and reads the whole manifest into memory, so keeping every scope's ran a 12 GB
        machine out of memory in the attended run's tune."""
        if scope in self._scopes:
            self._scopes.remove(scope)
        self._scopes.append(scope)
        for dropped in self._scopes[:-KEPT_SCOPES]:
            self._pools = {key: pool for key, pool in self._pools.items() if key[0] != dropped}
            self._retrievers = {key: each for key, each in self._retrievers.items() if key[0] != dropped}
        del self._scopes[:-KEPT_SCOPES]

    def scope_of(self, question: SplitQuestion) -> tuple[str, ...]:
        return tuple(scope_names(question, self._root))

    def documents(self, names: Iterable[str]) -> Documents:
        return {name: self._read(name) for name in names}

    def pool(self, documents: Documents, chunker: Chunker | None, size: int | None) -> Pool:
        key = (tuple(documents), chunker or "recipe", size)
        self._hold(key[0])
        if key not in self._pools:
            if chunker is None:
                pool = recipe_pool(
                    documents, self._root, self._class_for, self._embedder, self._cache, self._cache_directory
                )
            else:
                assert size is not None
                pool = standard_pool(documents, chunker, size, self._embedder, self._cache)
            self._pools[key] = pool
        return self._pools[key]

    def view_texts(self, question: SplitQuestion, selection: Selection) -> list[str]:
        """The document-side texts the question's scope needs embedded under the selection, so a fill can send them to the
        machine its data class allows before the sweep. A recipe pool that cannot be built has none, and neither has a
        question whose gold has no retrieval part, which the sweep never scores."""
        if score_context(question.gold, []) is None:
            return []
        documents = self.documents(scope_names(question, self._root))
        cuts = {(p.chunker, p.size) for p in selection.standard}
        texts = [t for chunker, size in sorted(cuts) for t in self.pool(documents, chunker, size).view_texts()]
        if selection.has_recipe:
            try:
                texts += self.pool(documents, None, None).view_texts()
            except RungUnavailable:
                pass
        return texts

    def retriever(self, documents: Documents, ranking: Ranking) -> Retriever:
        key = (tuple(documents), ranking)
        self._hold(key[0])
        if key not in self._retrievers:
            embedder = None if ranking == "keyword" else self._embedder
            self._retrievers[key] = open_retriever(
                documents, self._root, self._class_for, embedder, self._cache_directory, PRODUCT_RANKING[ranking]
            )
        return self._retrievers[key]

    def rows(self, question: SplitQuestion, selection: Selection) -> Iterator[Row]:
        """Every row of the question; none when its gold has no retrieval part."""
        if score_context(question.gold, []) is None:
            return
        documents = self.documents(scope_names(question, self._root))

        for pipeline in selection.standard:
            ranked = self.pool(documents, pipeline.chunker, pipeline.size).rank(question.text, pipeline.ranking)
            for budget in BUDGETS:
                for k in TOP_KS:
                    yield make_row(
                        question, "standard", pipeline, pipeline.ranking, budget, k, assemble(ranked, k, budget)
                    )
        for ranking in RANKINGS if selection.has_recipe else ():
            try:
                ranked = self.pool(documents, None, None).rank(question.text, ranking)
            except RungUnavailable as unavailable:
                yield from (
                    make_row(question, "recipe", None, ranking, b, k, note=str(unavailable))
                    for b in BUDGETS
                    for k in TOP_KS
                )
                continue
            for budget in BUDGETS:
                for k in TOP_KS:
                    yield make_row(question, "recipe", None, ranking, budget, k, assemble(ranked, k, budget))
        for ranking in RANKINGS if selection.has_jsonrag else ():
            for budget in BUDGETS:
                yield self._jsonrag_row(documents, question, ranking, budget)

    def _jsonrag_row(self, documents: Documents, question: SplitQuestion, ranking: Ranking, budget: int) -> Row:
        try:
            retriever = self.retriever(documents, ranking)
        except RungUnavailable as unavailable:
            return make_row(question, "jsonrag", None, ranking, budget, None, note=str(unavailable))
        try:
            context = jsonrag_context(retriever, question.text, budget, self._root, documents)
        except BudgetRefused as refused:
            # The budget is below the card and the first stub: nothing reaches the context, and the row says why.
            return make_row(question, "jsonrag", None, ranking, budget, None, context=[], note=str(refused))
        return make_row(question, "jsonrag", None, ranking, budget, None, context=context)


def sweep(sweeper: Sweeper, questions: Iterable[SplitQuestion], selection: Selection = FULL_SELECTION) -> Iterator[Row]:
    """Every row of the questions, a scope's questions together (in their given order) so that the sweeper builds each
    scope's pools and retrievers once while it keeps only the last few."""
    for question in sorted(questions, key=sweeper.scope_of):
        yield from sweeper.rows(question, selection)
