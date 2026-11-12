"""hybrid fuses dense and bm25-ident by reciprocal rank fusion with constant 60
(.spec/p1-retrieval-build.md, Behaviour 6): each candidate's fused score is the sum of 1/(60 + rank)
over the two lists and the order follows it (ticket criterion 4). The filters and the candidate set
are honoured before ranking (ticket, What to build), so the ranks are counted within the admitted
candidates. A list contributes a term only for a candidate it scores: dense scores every admitted
candidate, bm25-ident only those sharing a token with the query, so a candidate bm25-ident does not
match takes no term from it rather than a rank in index order
(p1_retrieval.retrievers.HybridRetriever).

The given rankings of the first three tests are ranked_corpus's (see conftest.py): dense [1, 3, 0, 2]
and bm25-ident [2, 3, 1, 0], every entry matched by both. Ranks count from 1. Each expected score is
written as 1/(60 + dense rank) + 1/(60 + bm25-ident rank), the second term absent where bm25-ident
does not match.
"""

import pytest

from jsonrag.provisional import Entry
from p1_retrieval.retrievers import build_retriever

# Two of four entries hold a query word: entry 3 holds ledger twice and entry 1 holds refund once, at
# equal length and equal document frequency, so bm25-ident ranks [3, 1] and matches neither entry 0
# nor entry 2. Dense cosines to (1, 0, 0): entry 0 is 1, entry 2 is 0.7071, entry 1 is 1/3, entry 3 is
# 0, giving [0, 2, 1, 3]. Had the unmatched entries been ranked 3 and 4 in index order, entry 0 would
# score 1/(60+1) + 1/(60+3) and lead.
PARTLY_MATCHED_QUERY = "refund ledger"
PARTLY_MATCHED_TEXTS = (
    "amber birch cedar dune",
    "refund fjord grove heron",
    "iris jade kelp lotus",
    "ledger ledger maple nectar",
)
PARTLY_MATCHED_VECTORS = {
    PARTLY_MATCHED_QUERY: (1.0, 0.0, 0.0),
    PARTLY_MATCHED_TEXTS[0]: (2.0, 0.0, 0.0),
    PARTLY_MATCHED_TEXTS[1]: (1.0, 2.0, 2.0),
    PARTLY_MATCHED_TEXTS[2]: (1.0, 1.0, 0.0),
    PARTLY_MATCHED_TEXTS[3]: (0.0, 0.0, 1.0),
}


def test_hybrid_fused_score_is_the_sum_of_reciprocal_ranks_with_constant_60(ranked_corpus):
    hybrid = build_retriever("hybrid", ranked_corpus.embedder)
    hybrid.index(ranked_corpus.entries)
    ranked = hybrid.retrieve(ranked_corpus.query, 4, candidates={0, 1, 2, 3}, explicit=[], extracted=[])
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
    hybrid = build_retriever("hybrid", ranked_corpus.embedder)
    hybrid.index(ranked_corpus.entries)
    ranked = hybrid.retrieve(ranked_corpus.query, 4, candidates={0, 1, 2, 3}, explicit=[], extracted=[])
    assert [hit.position for hit in ranked] == [1, 3, 2, 0]


def test_hybrid_ranks_within_the_admitted_candidates_before_fusing(ranked_corpus):
    # Without entry 1, dense ranks [3, 0, 2] and bm25-ident ranks [2, 3, 0].
    hybrid = build_retriever("hybrid", ranked_corpus.embedder)
    hybrid.index(ranked_corpus.entries)
    ranked = hybrid.retrieve(ranked_corpus.query, 4, candidates={0, 2, 3}, explicit=[], extracted=[])
    assert {hit.position: hit.score for hit in ranked} == pytest.approx(
        {
            0: 1 / (60 + 2) + 1 / (60 + 3),
            2: 1 / (60 + 3) + 1 / (60 + 1),
            3: 1 / (60 + 1) + 1 / (60 + 2),
        },
        rel=1e-6,
    )


def test_hybrid_gives_no_bm25_term_to_a_candidate_bm25_ident_does_not_match(table_embedder):
    hybrid = build_retriever("hybrid", table_embedder(PARTLY_MATCHED_VECTORS))
    hybrid.index([Entry(texts=(text,), filterable={}) for text in PARTLY_MATCHED_TEXTS])
    ranked = hybrid.retrieve(PARTLY_MATCHED_QUERY, 4, candidates={0, 1, 2, 3}, explicit=[], extracted=[])
    assert {hit.position: hit.score for hit in ranked} == pytest.approx(
        {
            0: 1 / (60 + 1),
            1: 1 / (60 + 3) + 1 / (60 + 2),
            2: 1 / (60 + 2),
            3: 1 / (60 + 4) + 1 / (60 + 1),
        },
        rel=1e-6,
    )
