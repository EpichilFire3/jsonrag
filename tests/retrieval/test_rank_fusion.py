"""hybrid fuses dense and bm25-ident by reciprocal rank fusion with constant 60
(.spec/p1-retrieval-build.md, Behaviour 6): each candidate's fused score is the sum of 1/(60 + rank)
over the two lists and the order follows it (ticket criterion 4). The filters and the candidate set
are honoured before ranking (ticket, What to build), so the ranks are counted within the admitted
candidates.

The two given rankings are ranked_corpus's (see conftest.py): dense [1, 3, 0, 2] and bm25-ident
[2, 3, 1, 0]. Ranks count from 1. Each expected score below is written as 1/(60 + dense rank) +
1/(60 + bm25-ident rank).
"""

import pytest

from p1_retrieval.retrievers import Bm25Retriever, DenseRetriever, HybridRetriever, split_identifiers


def hybrid_over(corpus):
    hybrid = HybridRetriever(DenseRetriever(corpus.embedder), Bm25Retriever(split_identifiers))
    hybrid.index(corpus.entries)
    return hybrid


def test_hybrid_fused_score_is_the_sum_of_reciprocal_ranks_with_constant_60(ranked_corpus):
    ranked = hybrid_over(ranked_corpus).retrieve(
        ranked_corpus.query, 4, candidates={0, 1, 2, 3}, explicit=[], extracted=[]
    )
    assert {hit.position: hit.score for hit in ranked} == pytest.approx(
        {
            0: 1 / (60 + 3) + 1 / (60 + 4),
            1: 1 / (60 + 1) + 1 / (60 + 3),
            2: 1 / (60 + 4) + 1 / (60 + 1),
            3: 1 / (60 + 2) + 1 / (60 + 2),
        },
        rel=1e-6,
    )


def test_hybrid_orders_candidates_by_fused_score(ranked_corpus):
    ranked = hybrid_over(ranked_corpus).retrieve(
        ranked_corpus.query, 4, candidates={0, 1, 2, 3}, explicit=[], extracted=[]
    )
    assert [hit.position for hit in ranked] == [1, 3, 2, 0]


def test_hybrid_ranks_within_the_admitted_candidates_before_fusing(ranked_corpus):
    # Without entry 1, dense ranks [3, 0, 2] and bm25-ident ranks [2, 3, 0].
    ranked = hybrid_over(ranked_corpus).retrieve(
        ranked_corpus.query, 4, candidates={0, 2, 3}, explicit=[], extracted=[]
    )
    assert {hit.position: hit.score for hit in ranked} == pytest.approx(
        {
            0: 1 / (60 + 2) + 1 / (60 + 3),
            2: 1 / (60 + 3) + 1 / (60 + 1),
            3: 1 / (60 + 1) + 1 / (60 + 2),
        },
        rel=1e-6,
    )
