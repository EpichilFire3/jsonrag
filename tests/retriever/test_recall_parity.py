"""Default matching keeps the recall the experiments recorded, in the real-data tier: recall@10 within 0.5 points of
each recorded figure.

Every vector comes from the embedding cache, document and query alike. For 3-large, each document text is first cut to
the model's input limit in cl100k_base tokens, as the experiment cut the strings it embedded. The embedder passed names
the model and revision a figure was recorded under and refuses to embed, so a text the cache lacks fails the figure,
saying how many are missing, and is never embedded. No network connection is allowed.

The view texts are the product's: each document is built once, over the hash embedder, and the texts that build embedded
are grouped by the operation each names in its "<METHOD> <path>" line. The operations are in the order the retriever
indexes them. W-SOC searches a domain's service files together, which one retriever does not, so the product's index is
built over the scope's operations and ranked by its own steps.

The queries are the recorded ones: the W-GURU decision set, the first 100 of each W-BIG specification (by the number in
the id) and all of W-SOC. These tests run only with --realdata.
"""

import re
from collections import defaultdict
from functools import cache
from pathlib import Path
from statistics import fmean

import pytest
import tiktoken
from matching_fixtures import RecordingEmbedder

from jsonrag.contracts import Hit
from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key
from jsonrag.matching import Index, fuse, order_best_first
from jsonrag.protocols import Embedder
from jsonrag.render import Renderer
from jsonrag_eval.queries import load_queries
from jsonrag_eval.scoring import score
from p1_retrieval.run import is_decisive

pytestmark = pytest.mark.realdata

# Loaded before the connection guard stands.
tiktoken.get_encoding("o200k_base")

CACHE = Path.home() / ".cache" / "jsonrag" / "embeddings"
OPERATION = re.compile(r"^(GET|PUT|POST|DELETE|OPTIONS|HEAD|PATCH|TRACE) (.+)$", re.MULTILINE)

# (model, revision, input limit)
BGE_SMALL = ("BAAI/bge-small-en-v1.5", "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a", 512)
BGE_BASE = ("BAAI/bge-base-en-v1.5", "a5beb1e3e68b9ab74eb54cfd186867f64f240e1a", 512)
LARGE = ("openai/text-embedding-3-large", "openrouter-api", 8191)


class CachedVectorsOnly(Embedder):
    """The identity of a model, which is all a cached vector needs. It never embeds."""

    def __init__(self, model, revision, input_limit):
        self._model = model
        self._revision = revision
        self._input_limit = input_limit

    @property
    def model(self):
        return self._model

    @property
    def revision(self):
        return self._revision

    @property
    def input_limit(self):
        return self._input_limit

    def count_tokens(self, texts, mode):
        raise AssertionError(f"{self._model} was asked to count {len(texts)} {mode} texts")

    def embed(self, texts, mode):
        raise AssertionError(f"{self._model} at {self._revision}: the cache lacks {len(texts)} {mode} texts")


def rank_dense(index, query):
    return [position for position, _ in index.rank(query, "dense", 10)]


def rank_hybrid(index, query):
    return [position for position, _ in index.rank(query, "hybrid", 10)]


def rank_at_equal_weight(index, query):
    return order_best_first(fuse(index.score_dense(query), index.score_lexical(query), 0.5))[:10]


def is_recorded(query, operations):
    """Whether a query of a scope with the number of operations given is among the recorded figures' queries."""
    if query.workload == "w-big":
        return int(query.id.rpartition("-")[2]) <= 100
    return query.workload == "w-soc" or is_decisive(query, "own", operations)


@pytest.fixture(scope="module")
def load_workload(corpus_root, build_corpus_document, make_hash_embedder, json_pointers):
    """The scopes of a workload, each as its operations and its recorded queries. An operation is its document, its
    pointer and its view texts."""

    @cache
    def read_operations(workload, document):
        embedder = RecordingEmbedder(make_hash_embedder())
        retriever = build_corpus_document(f"{workload}/{document}", embedder)
        views = defaultdict(list)
        for text in embedder.list_texts("document"):
            # The rest-of-document unit names no operation; the recorded figures rank the operations only.
            if text.partition("\n")[0] == "rest of document":
                continue
            method, path = OPERATION.search(text).groups()
            views[f"/paths/{json_pointers.escape(path)}/{method.lower()}"].append(text)
        # Positions break ties between equal scores, and a build embeds its texts by length, not in document order.
        order = Renderer(retriever.document, retriever.graph, retriever.adapter.mapping).list_primary()
        return [(document, pointer, views[pointer]) for pointer in sorted(views, key=order.index)]

    @cache
    def load(workload):
        queries = defaultdict(list)
        for query in load_queries(workload, root=corpus_root):
            queries[query.scope].append(query)
        scopes = []
        for scope, asked in queries.items():
            operations = [operation for document in scope for operation in read_operations(workload, document)]
            scopes.append((operations, [query for query in asked if is_recorded(query, len(operations))]))
        return [(operations, recorded) for operations, recorded in scopes if recorded]

    return load


def clip_to_limit(text, limit):
    """The text cut to the model's input limit in cl100k_base tokens, as the experiment embedded it. A decoded cut can
    re-encode longer than the cut, so the cut backs off by 8 tokens at a time until the text re-encodes within the
    limit."""
    encoding = tiktoken.get_encoding("cl100k_base")
    tokens = encoding.encode(text, disallowed_special=())
    if len(tokens) <= limit:
        return text
    cut = limit
    while True:
        clipped = encoding.decode(tokens[:cut])
        if len(encoding.encode(clipped, disallowed_special=())) <= limit:
            return clipped
        cut -= 8


def clip_scopes(scopes, limit):
    """The scopes with each document text cut to the limit. Query texts are untouched."""
    return [
        (
            [
                (document, pointer, [clip_to_limit(text, limit) for text in texts])
                for document, pointer, texts in operations
            ],
            queries,
        )
        for operations, queries in scopes
    ]


def count_missing(embedder, vectors, mode, texts):
    keys = [make_cache_key(embedder, mode, text) for text in sorted(set(texts))]
    return sum(row is None for row in vectors.get(keys))


def fail_on_missing_vectors(embedder, vectors, scopes):
    documents = [text for operations, _ in scopes for _, _, texts in operations for text in texts]
    queries = [query.text for _, recorded in scopes for query in recorded]
    missing = (
        count_missing(embedder, vectors, "document", documents),
        count_missing(embedder, vectors, "query", queries),
    )
    if missing != (0, 0):
        pytest.fail(
            f"{embedder.model} at revision {embedder.revision}: the cache at {CACHE} lacks the vectors of {missing[0]} "
            f"document texts and {missing[1]} query texts; nothing was embedded and the figure was not measured"
        )


def list_recalls(index, operations, queries, rank):
    """The recall@10 of each query."""
    recalls = []
    for query in queries:
        ranked = [operations[position] for position in rank(index, query.text)]
        hits = [Hit(document=document, pointers=(pointer,), text=pointer) for document, pointer, _ in ranked]
        recalls.append(score(query, hits, ks=(10,)).recall[10])
    return recalls


def figure(workload, identity, rank, target, name):
    """One recorded figure. A workload's figures run on one worker, which builds its documents once."""
    return pytest.param(
        workload, identity, rank, target, id=f"{workload}-{name}", marks=pytest.mark.xdist_group(f"recall-{workload}")
    )


@pytest.mark.parametrize(
    ("workload", "identity", "rank", "target"),
    [
        figure("w-guru", BGE_SMALL, rank_dense, 0.904, "bge-small-dense"),
        figure("w-big", BGE_SMALL, rank_dense, 0.652, "bge-small-dense"),
        figure("w-guru", LARGE, rank_dense, 0.965, "3-large-dense"),
        figure("w-big", LARGE, rank_dense, 0.813, "3-large-dense"),
        figure("w-guru", BGE_BASE, rank_dense, 0.929, "bge-base-dense"),
        figure("w-big", BGE_BASE, rank_dense, 0.722, "bge-base-dense"),
        figure("w-soc", BGE_SMALL, rank_at_equal_weight, 0.806, "bge-small-equal-weight-hybrid"),
        figure("w-guru", BGE_SMALL, rank_at_equal_weight, 0.904, "bge-small-equal-weight-hybrid"),
        figure("w-big", BGE_SMALL, rank_at_equal_weight, 0.642, "bge-small-equal-weight-hybrid"),
        figure("w-soc", BGE_BASE, rank_hybrid, 0.755, "bge-base-default-hybrid"),
        figure("w-guru", BGE_BASE, rank_hybrid, 0.927, "bge-base-default-hybrid"),
        figure("w-big", BGE_BASE, rank_hybrid, 0.728, "bge-base-default-hybrid"),
    ],
)
def test_recall_at_10_is_within_half_a_point_of_the_recorded_figure(
    workload, identity, rank, target, load_workload, no_hosted_endpoint
):
    embedder = CachedVectorsOnly(*identity)
    vectors = FileEmbeddingCache(CACHE)
    scopes = load_workload(workload)
    if identity == LARGE:
        scopes = clip_scopes(scopes, embedder.input_limit)
    fail_on_missing_vectors(embedder, vectors, scopes)
    recalls = []
    for operations, queries in scopes:
        index = Index([texts for _, _, texts in operations], embedder, vectors)
        recalls.extend(list_recalls(index, operations, queries, rank))
    measured = fmean(recalls)
    assert measured == pytest.approx(target, abs=0.005), (
        f"{workload}, {embedder.model}: recall@10 measured {measured:.4f} over {len(recalls)} queries, target {target}"
    )
