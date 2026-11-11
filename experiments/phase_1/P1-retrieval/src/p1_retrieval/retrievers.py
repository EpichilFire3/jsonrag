"""The card's four retrievers over the provisional retriever contract: bm25-default, bm25-ident, dense and
hybrid. Every one ranks every admitted candidate, so an entry that matches nothing still ranks, last."""

import re
import time
from collections.abc import Callable, Collection, Sequence

import bm25s
import numpy as np

from jsonrag.contracts import Leaf
from jsonrag.protocols import Embedder
from jsonrag.provisional import Constraint, Entry, Ranked, Retriever

RRF_CONSTANT = 60

# Word parts of one alphanumeric run: an acronym before a capitalised word (the "ID" of "userIDList"),
# a capitalised or lower-case word, or digits.
_WORD_PARTS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")


def split_identifiers(text: str) -> list[str]:
    """Lower-case word parts of camelCase, snake_case, kebab-case and path segments."""
    return [part.lower() for part in _WORD_PARTS.findall(text)]


def tokenize_default(text: str) -> list[str]:
    """The library's default tokenizer: lower-case word runs of two or more characters."""
    return bm25s.tokenize(text, return_ids=False, show_progress=False)[0]


def admits(filterable: dict[str, tuple[Leaf, ...]], constraint: Constraint) -> bool:
    values = filterable.get(constraint.key, ())
    if constraint.match == "exact":
        return constraint.value in values
    return any(isinstance(v, str) and v.startswith(str(constraint.value)) for v in values)


def admitted(
    entries: Sequence[Entry],
    candidates: Collection[int],
    explicit: Sequence[Constraint],
    extracted: Sequence[Constraint],
) -> list[int]:
    constraints = (*explicit, *extracted)
    return sorted(i for i in set(candidates) if all(admits(entries[i].filterable, c) for c in constraints))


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

    def best_per_entry(self, view_scores: np.ndarray) -> np.ndarray:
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
        positions = admitted(self._entries, candidates, explicit, extracted)
        return rank_best_first(self._views.best_per_entry(view_scores), positions, k)


class DenseRetriever:
    """Exact cosine by numpy brute force over vectors from the embedder contract."""

    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder

    def index(self, entries: Sequence[Entry]) -> None:
        self._entries = entries
        self._views = _Views(entries)
        self._vectors = _unit_rows(self._embedder.embed(self._views.texts, "document"))

    def retrieve(
        self,
        query: str,
        k: int,
        *,
        candidates: Collection[int],
        explicit: Sequence[Constraint],
        extracted: Sequence[Constraint],
    ) -> list[Ranked]:
        (query_vector,) = _unit_rows(self._embedder.embed([query], "query"))
        positions = admitted(self._entries, candidates, explicit, extracted)
        return rank_best_first(self._views.best_per_entry(self._vectors @ query_vector), positions, k)


class HybridRetriever:
    """Reciprocal rank fusion of two retrievers, over the candidates that meet the filters."""

    def __init__(self, dense: Retriever, bm25_ident: Retriever) -> None:
        self._members = (dense, bm25_ident)

    def index(self, entries: Sequence[Entry]) -> None:
        self._entries = entries
        for member in self._members:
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
        positions = admitted(self._entries, candidates, explicit, extracted)
        fused = np.zeros(len(self._entries))
        for member in self._members:
            ranking = member.retrieve(query, len(positions), candidates=positions, explicit=(), extracted=())
            for rank, hit in enumerate(ranking, start=1):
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

    def percentiles(self) -> tuple[float, float]:
        """The p50 and p95 of the recorded latencies."""
        p50, p95 = np.percentile(self.latencies, [50, 95])
        return float(p50), float(p95)


def _unit_rows(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def make_retrievers(embedder: Embedder) -> dict[str, Retriever]:
    """Fresh instances, so hybrid's members never share an index with the stand-alone retrievers."""
    return {
        "bm25-default": Bm25Retriever(tokenize_default),
        "bm25-ident": Bm25Retriever(split_identifiers),
        "dense": DenseRetriever(embedder),
        "hybrid": HybridRetriever(DenseRetriever(embedder), Bm25Retriever(split_identifiers)),
    }
