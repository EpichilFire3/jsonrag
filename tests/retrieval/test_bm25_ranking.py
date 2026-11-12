"""bm25-ident finds a word inside an identifier, bm25-default does not (.spec/p1-retrieval-build.md,
Behaviour 6; ticket criterion 2), and a multi-view segment matches through any of its views (ticket,
What to build: "A segment with several embedded texts (multi-view) scores by its best view").

The segment under test sits at position 2 of 4, never at position 0, so a ranking that falls back
to position order on a tie cannot put it first by accident. Every query word occurs in one segment
only, so its BM25 weight is positive under every IDF variant bm25s offers. The BM25 levels read no
embedder; build_retriever is given the hash embedder because its signature takes one.
"""

import pytest

from jsonrag.provisional import Entry
from p1_retrieval.retrievers import build_retriever

ALL_FOUR = {0, 1, 2, 3}


@pytest.mark.parametrize(
    ("identifier_text", "query"),
    [
        pytest.param("call getUserById for one account", "user", id="camelCase"),
        pytest.param("read the field user_id from the token", "user", id="snake_case"),
        pytest.param("send the x-rate-limit header", "rate", id="kebab-case"),
        pytest.param("GET /users/{id}/posts returns a page", "posts", id="path-segments"),
    ],
)
def test_bm25_ident_ranks_first_the_segment_whose_identifier_holds_the_query_word(
    hash_embedder, identifier_text, query
):
    retriever = build_retriever("bm25-ident", hash_embedder)
    texts = ("list all pets", "cancel an authorised payment", identifier_text, "health check")
    retriever.index([Entry(texts=(text,), filterable={}) for text in texts])
    ranked = retriever.retrieve(query, 4, candidates=ALL_FOUR, explicit=[], extracted=[])
    assert ranked[0].position == 2


def test_bm25_default_does_not_match_a_word_found_only_inside_a_camelcase_identifier(hash_embedder):
    retriever = build_retriever("bm25-default", hash_embedder)
    texts = ("list all pets", "cancel an authorised payment", "call getUserById for one account", "health check")
    retriever.index([Entry(texts=(text,), filterable={}) for text in texts])
    ranked = retriever.retrieve("user", 4, candidates=ALL_FOUR, explicit=[], extracted=[])
    assert max((hit.score for hit in ranked), default=0.0) == 0.0


@pytest.mark.parametrize("retriever_level", ["bm25-default", "bm25-ident"])
def test_bm25_ranks_first_a_multi_view_segment_matching_through_a_later_view(hash_embedder, retriever_level):
    retriever = build_retriever(retriever_level, hash_embedder)
    retriever.index(
        [
            Entry(texts=("track the orders",), filterable={}),
            Entry(texts=("download an invoice",), filterable={}),
            Entry(texts=("list all pets", "issue a refund", "health check"), filterable={}),
            Entry(texts=("read the ledger",), filterable={}),
        ]
    )
    ranked = retriever.retrieve("refund", 4, candidates=ALL_FOUR, explicit=[], extracted=[])
    assert ranked[0].position == 2
