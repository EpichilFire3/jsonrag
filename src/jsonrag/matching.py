"""Ranking of primary units by their view texts: the dense ranking, the bm25-ident ranking and their fusion.

The rankers are copies of the experiment record's (p1_retrieval.retrievers) over one flat list of view texts and the
segment each belongs to; the product never imports an experiment.
"""

import logging
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Sequence
from typing import Literal, cast

import bm25s
import bm25s.stopwords
import numpy as np
from numpy.typing import NDArray

from jsonrag.embedding_cache import PART, SLOW_EMBED_HINT, embed_cached, make_cache_key
from jsonrag.protocols import Embedder, EmbeddingCache, Vectors
from jsonrag.provisional import Ranked

logger = logging.getLogger(__name__)

Ranking = Literal["hybrid", "dense", "lexical"]
FUSION_WEIGHTS = (0.5, 0.75)  # the dense weights a retriever takes
RRF_CONSTANT = 60  # P1's
DENSE_WEIGHT = 0.75  # of the fused score; the bm25-ident ranking takes the rest
QUERIES_KEPT = 256  # distinct queries whose vectors an Index keeps in memory

_STOPWORDS = frozenset(bm25s.stopwords.STOPWORDS_EN)

Scores = NDArray[np.float64]


# A boundary inside an identifier: lower-case or digit before a capital ("getUser"), an acronym before a
# capitalised word ("ID" and "List" of "userIDList"), or an underscore, which the default token pattern keeps inside a
# word. Not before a bare plural "s": "IDs" stays whole.
_IDENTIFIER_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])(?![A-Z]s(?![a-z]))|_")


_WORDS = re.compile(r"(?u)\b\w\w+\b").findall


def split_words(text: str) -> list[str]:
    """What split_identifiers gives, one call at a time without the tokenizer's per-call cost: the leaf table splits
    every key and value of a document and the bm25-ident index every view text, and bm25s.tokenize takes over 100
    microseconds a call."""
    return [word for word in _WORDS(_IDENTIFIER_BOUNDARY.sub(" ", text).lower()) if word not in _STOPWORDS]


def split_identifiers(text: str) -> list[str]:
    """The bm25s default tokenizer (lower-case word runs of two or more characters, English stopwords dropped) after
    identifiers are cut at camelCase, snake_case, kebab-case and path segment boundaries."""
    tokens = bm25s.tokenize(_IDENTIFIER_BOUNDARY.sub(" ", text), return_ids=False, show_progress=False)
    return cast(list[list[str]], tokens)[0]  # with return_ids=False the library types its result as a union


def order_best_first(scores: Scores) -> list[int]:
    """Positions by descending score, ties by position so two runs agree."""
    return np.lexsort((np.arange(len(scores)), -scores)).tolist()


def fuse(dense: Scores, lexical: Scores, weight: float = DENSE_WEIGHT) -> Scores:
    """Weighted reciprocal rank fusion: `weight` / (k + dense rank) plus (1 - weight) / (k + bm25-ident rank), ranks from
    1. A list ranks a segment only when it scores it: dense scores every segment, bm25-ident only those that share a
    token with the query, so the others take no term from it. At weight 0.5 the order is P1's equal-weight hybrid."""
    fused = np.zeros(len(dense))
    for scores, share, floor in ((dense, weight, -np.inf), (lexical, 1 - weight, 0.0)):
        for rank, position in enumerate(order_best_first(scores), start=1):
            if scores[position] > floor:
                fused[position] += share / (RRF_CONSTANT + rank)
    return fused


class Index:
    """The dense and the bm25-ident index over the view texts of segments, one entry per view text."""

    def __init__(
        self,
        views: Sequence[Sequence[str]],
        embedder: Embedder | None,
        cache: EmbeddingCache | None,
        vectors: Vectors | None = None,
        lexical_texts: Sequence[str] = (),
    ) -> None:
        """`views` holds the texts of each segment. Vectors come through the cache, so only the texts it lacks reach
        the embedder; with no cache every text does. `vectors` are the normalised ones of an earlier Index over the
        same views (`self.vectors`): nothing is embedded then. With no embedder the index is lexical only: no text
        and no query is embedded, and `score_dense` refuses. `lexical_texts` holds, for the first segments, one more
        text each ("" for none) that only the bm25-ident index reads: it is never embedded, so a segment whose views
        leave out its values can still be found by them without a new text to embed."""
        self.views = views
        self.embedder = embedder
        self._cache = cache
        self._queries: OrderedDict[str, Vectors] = OrderedDict()
        self._queries_lock = threading.Lock()
        self._count = len(views)
        self._owner = np.repeat(np.arange(len(views)), [len(texts) for texts in views])
        self.vectors: Vectors = np.empty((0, 0), dtype=np.float32)
        if not views:
            return
        texts = [text for segment in views for text in segment]
        if embedder is not None and vectors is None:
            started = time.perf_counter()
            vectors = self._embed(embedder, texts)
            self.vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
            logger.debug("embedded %d view texts in %.2f s", len(texts), time.perf_counter() - started)
        elif embedder is not None and vectors is not None:
            self.vectors = vectors
        started = time.perf_counter()
        extra = [(segment, text) for segment, text in enumerate(lexical_texts) if text]
        self._lexical_owner = np.concatenate([self._owner, np.array([segment for segment, _ in extra], dtype=np.intp)])
        self._lexical = bm25s.BM25()
        self._lexical.index([split_words(text) for text in [*texts, *(text for _, text in extra)]], show_progress=False)
        logger.debug("indexed %d view texts in bm25-ident in %.2f s", len(texts), time.perf_counter() - started)

    def _embed(self, embedder: Embedder, texts: Sequence[str]) -> Vectors:
        if self._cache is not None:
            return embed_cached(embedder, self._cache, texts, "document")
        is_long = len(texts) > PART
        if is_long:  # a WARNING, because the default logging shows nothing below it and a long embed looks like a hang
            logger.warning(
                "embedding %d texts; no vector is kept, so every build embeds them again; %s",
                len(texts),
                SLOW_EMBED_HINT,
            )
        vectors = embedder.embed(texts, "document")
        if is_long:
            logger.info("embedded texts 1 to %d of %d", len(texts), len(texts))
        return vectors

    def _embed_query(self, query: str) -> Vectors:
        """The query's vector: the one of the last QUERIES_KEPT distinct queries, else the cache's, else the embedder's.
        A query is read from the cache and never written to it: every put is a shard file, and queries do not repeat
        across builds the way view texts do."""
        embedder = self.embedder
        if embedder is None:
            raise ValueError('the dense ranking needs an embedder, and this index is lexical: use ranking="lexical"')
        with self._queries_lock:
            if query in self._queries:
                self._queries.move_to_end(query)
                return self._queries[query]
        vector = None
        if self._cache is not None:
            (vector,) = self._cache.get([make_cache_key(embedder, "query", query)])
        if vector is None:
            (vector,) = embedder.embed([query], "query")
        with self._queries_lock:
            self._queries[query] = vector
            if len(self._queries) > QUERIES_KEPT:
                self._queries.popitem(last=False)
        return vector

    def _take_best_view(self, view_scores: NDArray[np.floating], owner: NDArray[np.intp]) -> Scores:
        best = np.full(self._count, -np.inf)
        np.maximum.at(best, owner, view_scores)
        return best

    def score_dense(self, query: str) -> Scores:
        """Each segment's best view: the highest cosine similarity over its view texts, exact."""
        if not self._count:
            return np.zeros(0)
        vector = self._embed_query(query)
        return self._take_best_view(self.vectors @ (vector / np.linalg.norm(vector)), self._owner)

    def score_lexical(self, query: str) -> Scores:
        """Each segment's best text's bm25 score, its lexical text included; 0 for a segment that shares no token with
        the query."""
        if not self._count:
            return np.zeros(0)
        tokens = split_identifiers(query)
        scores = self._lexical.get_scores(tokens) if tokens else np.zeros(len(self._lexical_owner))
        return self._take_best_view(scores, self._lexical_owner)

    def rank(
        self,
        query: str,
        ranking: Ranking,
        limit: int,
        among: Sequence[int] | None = None,
        weight: float = DENSE_WEIGHT,
    ) -> list[Ranked]:
        """The first `limit` segments, best first, with the rank score: the cosine under `dense`, the fused score under
        `hybrid` (the dense order at `weight`), the bm25 score under `lexical`, which lists no segment that shares no token with the query. With
        `among`, the positions of the segments to rank, they alone are ranked, ranks and fusion included."""
        if not self._count:
            return []
        positions = np.arange(self._count) if among is None else np.unique(np.asarray(among, dtype=np.intp))
        if ranking == "lexical":
            scores = self.score_lexical(query)[positions]
            order = [place for place in order_best_first(scores) if scores[place] > 0]
        else:
            scores = self.score_dense(query)[positions]
            if ranking == "hybrid":
                scores = fuse(scores, self.score_lexical(query)[positions], weight)
            order = order_best_first(scores)
        return [Ranked(int(positions[place]), float(scores[place])) for place in order[:limit]]
