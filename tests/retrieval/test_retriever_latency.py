"""Each query's latency is recorded so p50 and p95 can be reported (.spec/p1-retrieval-build.md,
Behaviour 6; ticket criterion 8), by Timed, a retriever that records each query's wall-clock latency
in seconds around any of the four levels.

The clock Timed reads is not part of its surface, so the percentile test places known latencies in
the recorded list. The 21 values sit on plateaus: the 9th to 13th smallest are 0.01 and the two
largest 0.5, so the linear, nearest-rank, inclusive, exclusive and Hazen definitions all give p50
0.01 and p95 0.5, while p90 would give 0.1 and the mean 0.066. They are listed unsorted.
"""

import pytest

from jsonrag.provisional import Entry
from p1_retrieval.retrievers import Timed, build_retriever

LATENCY_ENTRIES = [
    Entry(texts=("list all pets", "GET /pets"), filterable={"method": ("GET",)}),
    Entry(texts=("cancel an authorised payment",), filterable={"method": ("POST",)}),
    Entry(texts=("health check",), filterable={}),
]
EVERY_LATENCY_ENTRY = {0, 1, 2}

RECORDED_LATENCIES = [
    0.06,
    0.01,
    0.5,
    0.003,
    0.01,
    0.02,
    0.008,
    0.1,
    0.001,
    0.01,
    0.04,
    0.005,
    0.5,
    0.01,
    0.002,
    0.03,
    0.007,
    0.01,
    0.05,
    0.004,
    0.006,
]


# Timed wraps any retriever the same way, and each level's own ranking is pinned in its ranking file, so the
# wrapper is read over one level.
@pytest.mark.parametrize("retriever_level", ["dense"])
def test_timed_retriever_records_one_latency_per_query(retriever_level, hash_embedder):
    timed = Timed(build_retriever(retriever_level, hash_embedder))
    timed.index(LATENCY_ENTRIES)

    timed.retrieve("list the pets", 3, candidates=EVERY_LATENCY_ENTRY, explicit=[], extracted=[])
    timed.retrieve("cancel a payment", 3, candidates=EVERY_LATENCY_ENTRY, explicit=[], extracted=[])
    timed.retrieve("check health", 3, candidates=EVERY_LATENCY_ENTRY, explicit=[], extracted=[])

    assert [latency >= 0.0 for latency in timed.latencies] == [True, True, True]


@pytest.mark.parametrize(
    ("retriever_level", "best_first"),
    [
        pytest.param("hybrid", [1, 3, 2, 0], id="hybrid"),
    ],
)
def test_timed_retriever_returns_the_wrapped_retrievers_ranking(retriever_level, ranked_corpus, best_first):
    timed = Timed(build_retriever(retriever_level, ranked_corpus.embedder))
    timed.index(ranked_corpus.entries)
    ranked = timed.retrieve(ranked_corpus.query, 4, candidates={0, 1, 2, 3}, explicit=[], extracted=[])
    assert [hit.position for hit in ranked] == best_first


def test_timed_retriever_reports_p50_and_p95_of_the_recorded_latencies(hash_embedder):
    timed = Timed(build_retriever("bm25-ident", hash_embedder))
    timed.latencies.extend(RECORDED_LATENCIES)
    assert timed.compute_percentiles() == pytest.approx((0.01, 0.5))
