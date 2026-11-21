"""The card's four retrievers over the provisional retriever contract: bm25-default, bm25-ident, dense and
hybrid. Every one ranks every admitted candidate, so an entry that matches nothing still ranks, last."""

import re
import time
from collections.abc import Callable, Collection, Sequence
from typing import Literal, cast, get_args

import bm25s
import numpy as np

from jsonrag.protocols import Embedder
from jsonrag.provisional import Constraint, Entry, Ranked, Retriever
from p1_retrieval.constraints import admits

RRF_CONSTANT = 60

# A boundary inside an identifier: lower-case or digit before a capital ("getUser"), an acronym before a
# capitalised word ("ID" and "List" of "userIDList"; "XML" and "To" of "convertXMLToJSON"), or an underscore,
# which the default token pattern keeps inside a word. Not before a bare plural "s": "IDs" stays whole, as
# bm25-default keeps it.
_IDENTIFIER_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])(?![A-Z]s(?![a-z]))|_")


def tokenize_default(text: str) -> list[str]:
    """The library's default tokenizer: lower-case, word runs of two or more characters, English
    stopwords dropped."""
    # With return_ids=False the library returns token strings; its signature types the result as a union.
    return cast(list[list[str]], bm25s.tokenize(text, return_ids=False, show_progress=False))[0]


def split_identifiers(text: str) -> list[str]:
    """The default tokenizer after identifiers are cut at camelCase, snake_case, kebab-case and path
    segment boundaries, so bm25-default and bm25-ident differ only in that splitting."""
    return tokenize_default(_IDENTIFIER_BOUNDARY.sub(" ", text))


def select_admitted(
    entries: Sequence[Entry],
    candidates: Collection[int],
    explicit: Sequence[Constraint],
    extracted: Sequence[Constraint],
) -> list[int]:
    constraints = (*explicit, *extracted)
    return sorted(i for i in set(candidates) if admits(entries[i].filterable, constraints))


def rank_best_first(scores: np.ndarray, positions: Sequence[int], k: int) -> list[Ranked]:
    """Positions by descending score, ties by position so two runs agree."""
    order = sorted(positions, key=lambda p: (-scores[p], p))
    return [Ranked(position=p, score=float(scores[p])) for p in order[:k]]


class _Views:
    """The flat list of every entry's texts, and the entry each text belongs to."""

    def __init__(self, entries: Sequence[Entry]) -> None:
        self.texts = [text for entry in entries for text in entry.texts]
        self.owner = np.repeat(np.arange(len(entries)), [len(entry.texts) for entry in entries])
        self.entry_count = len(entries)

    def take_best_view(self, view_scores: np.ndarray) -> np.ndarray:
        best = np.full(self.entry_count, -np.inf)
        np.maximum.at(best, self.owner, view_scores)
        return best


class Bm25Retriever:
    def __init__(self, tokenize: Callable[[str], list[str]]) -> None:
        self._tokenize = tokenize

    def index(self, entries: Sequence[Entry]) -> None:
        self._entries = entries
        self._views = _Views(entries)
        self._bm25 = bm25s.BM25()
        self._bm25.index([self._tokenize(text) for text in self._views.texts], show_progress=False)

    def retrieve(
        self,
        query: str,
        k: int,
        *,
        candidates: Collection[int],
        explicit: Sequence[Constraint],
        extracted: Sequence[Constraint],
    ) -> list[Ranked]:
        tokens = self._tokenize(query)
        view_scores = self._bm25.get_scores(tokens) if tokens else np.zeros(len(self._views.texts))
        positions = select_admitted(self._entries, candidates, explicit, extracted)
        return rank_best_first(self._views.take_best_view(view_scores), positions, k)


class DenseRetriever:
    """Exact cosine by numpy brute force over vectors from the embedder contract."""

    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder

    def index(self, entries: Sequence[Entry]) -> None:
        self._entries = entries
        self._views = _Views(entries)
        self._vectors = normalize_rows(self._embedder.embed(self._views.texts, "document"))

    def retrieve(
        self,
        query: str,
        k: int,
        *,
        candidates: Collection[int],
        explicit: Sequence[Constraint],
        extracted: Sequence[Constraint],
    ) -> list[Ranked]:
        (query_vector,) = normalize_rows(self._embedder.embed([query], "query"))
        positions = select_admitted(self._entries, candidates, explicit, extracted)
        return rank_best_first(self._views.take_best_view(self._vectors @ query_vector), positions, k)


class HybridRetriever:
    """Reciprocal rank fusion of dense and bm25-ident, over the candidates that meet the filters. A list
    ranks a candidate only when it scores it: dense scores every candidate, bm25 only those sharing a
    token with the query, so unmatched candidates take no term from it rather than ranks in index order."""

    def __init__(self, dense: Retriever, bm25_ident: Retriever) -> None:
        self._members = ((dense, -np.inf), (bm25_ident, 0.0))

    def index(self, entries: Sequence[Entry]) -> None:
        self._entries = entries
        for member, _ in self._members:
            member.index(entries)

    def retrieve(
        self,
        query: str,
        k: int,
        *,
        candidates: Collection[int],
        explicit: Sequence[Constraint],
        extracted: Sequence[Constraint],
    ) -> list[Ranked]:
        positions = select_admitted(self._entries, candidates, explicit, extracted)
        fused = np.zeros(len(self._entries))
        for member, floor in self._members:
            ranking = member.retrieve(query, len(positions), candidates=positions, explicit=(), extracted=())
            for rank, hit in enumerate(ranking, start=1):
                if hit.score > floor:
                    fused[hit.position] += 1 / (RRF_CONSTANT + rank)
        return rank_best_first(fused, positions, k)


class Timed:
    """A retriever that records each query's wall-clock latency in seconds."""

    def __init__(self, retriever: Retriever) -> None:
        self._retriever = retriever
        self.latencies: list[float] = []

    def index(self, entries: Sequence[Entry]) -> None:
        self._retriever.index(entries)

    def retrieve(
        self,
        query: str,
        k: int,
        *,
        candidates: Collection[int],
        explicit: Sequence[Constraint],
        extracted: Sequence[Constraint],
    ) -> list[Ranked]:
        start = time.perf_counter()
        ranked = self._retriever.retrieve(query, k, candidates=candidates, explicit=explicit, extracted=extracted)
        self.latencies.append(time.perf_counter() - start)
        return ranked

    def compute_percentiles(self) -> tuple[float, float]:
        """The p50 and p95 of the recorded latencies."""
        p50, p95 = np.percentile(self.latencies, [50, 95])
        return float(p50), float(p95)


def normalize_rows(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


RetrieverLevel = Literal["bm25-default", "bm25-ident", "dense", "hybrid"]
RETRIEVER_LEVELS: tuple[RetrieverLevel, ...] = get_args(RetrieverLevel)


def build_retriever(level: RetrieverLevel, embedder: Embedder) -> Retriever:
    """A fresh retriever of one card level; hybrid builds its own members, so no two share an index."""
    match level:
        case "bm25-default":
            return Bm25Retriever(tokenize_default)
        case "bm25-ident":
            return Bm25Retriever(split_identifiers)
        case "dense":
            return DenseRetriever(embedder)
        case "hybrid":
            return HybridRetriever(DenseRetriever(embedder), Bm25Retriever(split_identifiers))
