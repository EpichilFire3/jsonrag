"""dense ranks by exact in-process brute-force cosine over the embedder's vectors
(.spec/p1-retrieval-build.md, Behaviour 6): the order equals the cosine order and two runs agree
(ticket criterion 3), and a multi-view segment scores by its best view (ticket criterion 5).

The vectors are not unit length and one cosine is negative, so a dot product or a distance ranks
them differently from cosine. Every expected value is the hand-computed cosine to the query vector
(1, 0, 0).
"""

import pytest

from jsonrag.provisional import Entry, Ranked
from p1_retrieval.retrievers import build_retriever

QUERY = "which way is east"

# Cosine to (1, 0, 0): north 0, north-east 0.7071, up-and-east 1/3, west -1, east 1. By dot product
# up-and-east (2) would come before north-east (1); by Euclidean distance north-east would come first.
COSINE_TEXTS = ("north", "north-east", "up and east", "west", "east")
COSINE_VECTORS = {
    QUERY: (1.0, 0.0, 0.0),
    "north": (0.0, 1.0, 0.0),
    "north-east": (1.0, 1.0, 0.0),
    "up and east": (2.0, 4.0, 4.0),
    "west": (-1.0, 0.0, 0.0),
    "east": (3.0, 0.0, 0.0),
}

# Five candidates share one vector, so only the tie order can differ between runs.
TIED_TEXTS = ("tie one", "best", "tie two", "tie three", "worst", "tie four", "tie five")
TIED_VECTORS = {
    QUERY: (1.0, 0.0, 0.0),
    "tie one": (1.0, 1.0, 0.0),
    "best": (1.0, 0.0, 0.0),
    "tie two": (1.0, 1.0, 0.0),
    "tie three": (1.0, 1.0, 0.0),
    "worst": (0.0, 1.0, 0.0),
    "tie four": (1.0, 1.0, 0.0),
    "tie five": (1.0, 1.0, 0.0),
}

# Three views with cosines 0, 0.7071 and 1/3: the best view sits in the middle, so neither the first
# (0) nor the last (1/3) view, the mean of the cosines (0.347) or the cosine of the mean vector (0.408)
# equals the maximum.
VIEW_TEXTS = ("orthogonal view", "near view", "far view")
VIEW_VECTORS = {
    QUERY: (1.0, 0.0, 0.0),
    "orthogonal view": (0.0, 1.0, 0.0),
    "near view": (1.0, 1.0, 0.0),
    "far view": (1.0, 2.0, 2.0),
}


def test_dense_ranks_candidates_in_brute_force_cosine_order(table_embedder):
    dense = build_retriever("dense", table_embedder(COSINE_VECTORS))
    dense.index([Entry(texts=(text,), filterable={}) for text in COSINE_TEXTS])
    ranked = dense.retrieve(QUERY, 5, candidates={0, 1, 2, 3, 4}, explicit=[], extracted=[])
    assert [hit.position for hit in ranked] == [4, 1, 2, 0, 3]


def test_dense_returns_identical_rankings_on_two_runs(table_embedder):
    first_run = build_retriever("dense", table_embedder(TIED_VECTORS))
    first_run.index([Entry(texts=(text,), filterable={}) for text in TIED_TEXTS])
    second_run = build_retriever("dense", table_embedder(TIED_VECTORS))
    second_run.index([Entry(texts=(text,), filterable={}) for text in TIED_TEXTS])
    candidates = set(range(len(TIED_TEXTS)))

    first = first_run.retrieve(QUERY, 7, candidates=candidates, explicit=[], extracted=[])
    second = second_run.retrieve(QUERY, 7, candidates=candidates, explicit=[], extracted=[])

    assert [hit.position for hit in first] == [hit.position for hit in second]


def test_dense_scores_a_multi_view_segment_by_the_best_of_its_three_views(table_embedder):
    dense = build_retriever("dense", table_embedder(VIEW_VECTORS))
    dense.index([Entry(texts=VIEW_TEXTS, filterable={})])
    ranked = dense.retrieve(QUERY, 1, candidates={0}, explicit=[], extracted=[])
    assert ranked == [Ranked(position=0, score=pytest.approx(0.70710678, abs=1e-6))]
