"""Scoring from the shared embedding cache: P1's own `answer` for every P1 Cell, and a composed retriever for the
breadcrumb-fallback form (cell 2). Nothing is embedded here: a text the cache lacks stops the run.

  python harness/score.py <model> <workload> [cell-number ...]     (cells default to 1..7 and the naive floor)
Writes results/perq/<model>.<workload>.<cell>.json = {query_id: [recall@10, mrr@10, specification]} and prints one line
per cell."""
import json
import sys
import time

import numpy as np

from common import *  # noqa: F403
from jsonrag.contracts import Hit  # noqa: F401
from jsonrag.protocols import Embedder
from jsonrag_eval.scoring import score
from p1_retrieval.indexes import Embeddings, Scope
from p1_retrieval.measures import KS, answer
from p1_retrieval.retrievers import Bm25Retriever, DenseRetriever, HybridRetriever, split_identifiers
from p1_retrieval.indexes import _Remembered  # noqa: F401

RESULTS = SUB / "results" / "perq"
CLIP_ENC = None


def clip_large(text: str) -> str:
    """P1's re-check clip (run.py CardRun._clip)."""
    global CLIP_ENC
    import tiktoken

    CLIP_ENC = CLIP_ENC or tiktoken.get_encoding("cl100k_base")
    limit = LARGE[2]
    ids = CLIP_ENC.encode(text, disallowed_special=())
    clipped, cut = text, limit
    while len(CLIP_ENC.encode(clipped, disallowed_special=())) > limit:
        clipped, cut = CLIP_ENC.decode(ids[:cut]), max(cut - 8, 0)
    return clipped


class CacheOnly(Embedder):
    """The cached model's identity; embedding is refused, so a score never hides a missing vector."""

    def __init__(self, model: str):
        self._m = MODELS[model]

    model = property(lambda self: self._m[0])
    revision = property(lambda self: self._m[1])
    input_limit = property(lambda self: self._m[2])

    def count_tokens(self, texts, mode):
        return [0] * len(texts)

    def embed(self, texts, mode):
        raise RuntimeError(f"{len(texts)} {mode} texts are not in the embedding cache")


def vectors_for(model: str) -> Embeddings:
    return Embeddings(CacheOnly(model), cache(), clip=clip_large if model == "3-large" else None)


class SplitHybrid(HybridRetriever):
    """Reciprocal rank fusion of a dense member over one build's entries and BM25-ident over another's: the
    breadcrumb-fallback form, whose members read different texts of the same operations."""

    def index_split(self, dense_entries, bm25_entries):
        self._entries = dense_entries
        (dense, _), (bm25, _) = self._members
        dense.index(dense_entries)
        bm25.index(bm25_entries)


def measure(query, hits):
    s10 = score(query, hits[:10], KS)
    return [score(query, hits, KS).recall[10], s10.reciprocal_rank]


def run_standard(corpus: Corpus, model: str, spec: str) -> dict:
    c = cell(spec)
    vectors = vectors_for(model)
    pieces = corpus.pieces(Build.of(c))
    if c.retriever in ("dense", "hybrid"):
        vectors.fill([t for p in pieces.values() for e in p.texts for t in e], "document")
        vectors.fill([q.text for q in corpus.queries], "query")
    view = vectors.view(None)
    out = {}
    for files, queries in corpus.scopes().items():
        scope = Scope([pieces[f] for f in files])
        for a in answer(c, scope, queries, view):
            out[a.query.id] = measure(a.query, a.hits) + [corpus.strata[a.query.id].specification]
    return out


def run_fallback(corpus: Corpus, model: str, dense_spec=FALLBACK_DENSE, bm25_spec=FALLBACK_BM25) -> dict:
    cd, cb = cell(dense_spec), cell(bm25_spec)
    vectors = vectors_for(model)
    pd, pb = corpus.pieces(Build.of(cd)), corpus.pieces(Build.of(cb))
    vectors.fill([t for p in pd.values() for e in p.texts for t in e], "document")
    vectors.fill([q.text for q in corpus.queries], "query")
    view = vectors.view(None)
    out = {}
    for files, queries in corpus.scopes().items():
        sd, sb = Scope([pd[f] for f in files]), Scope([pb[f] for f in files])
        assert [h.pointers for h in sd.hits] == [h.pointers for h in sb.hits], "the two builds cut differently"
        retriever = SplitHybrid(DenseRetriever(view), Bm25Retriever(split_identifiers))
        retriever.index_split(sd._entries, sb._entries)
        everything = tuple(range(len(sd.hits)))
        for query in queries:
            ranked = retriever.retrieve(query.text, max(KS), candidates=everything, explicit=(), extracted=())
            hits = [sd.hits[r.position] for r in ranked]
            out[query.id] = measure(query, hits) + [corpus.strata[query.id].specification]
    return out


def mean(result: dict) -> tuple[float, float]:
    return float(np.mean([v[0] for v in result.values()])), float(np.mean([v[1] for v in result.values()]))


def save(model: str, workload: str, name: str, result: dict) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{model}.{workload}.{name}.json").write_text(json.dumps(result, sort_keys=True))


def cellname(n):
    return "naive" if n == "naive" else f"c{n}"


def cell_run(corpus, model, number):
    if number == "naive":
        return run_standard(corpus, "bge-small", NAIVE)  # BM25 only: no vectors are read
    if number == 2:
        return run_fallback(corpus, model)
    return run_standard(corpus, model, CELLS[number])


if __name__ == "__main__":
    model, workload = sys.argv[1], sys.argv[2]
    numbers = [int(x) if x != "naive" else "naive" for x in sys.argv[3:]] or [1, 2, 3, 4, 5, 6, 7, "naive"]
    corpus = Corpus(workload)
    for n in numbers:
        t0 = time.time()
        try:
            result = cell_run(corpus, model, n)
        except RuntimeError as error:  # a text the cache lacks: this cell cannot be scored for this model
            print(f"SKIP {model} {workload} {cellname(n)}: {error}", flush=True)
            continue
        name = cellname(n)
        if n == "naive" and model != "bge-small":
            continue  # BM25 is model-free: scored once, stored under bge-small
        save(model, workload, name, result)
        r, m = mean(result)
        print(f"{model:9s} {workload:7s} {name:6s} n={len(result)} recall@10={r:.4f} mrr@10={m:.4f} ({time.time() - t0:.0f}s)", flush=True)
