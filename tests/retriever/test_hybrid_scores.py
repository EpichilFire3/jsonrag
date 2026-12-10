"""The hybrid ranking is weighted reciprocal rank fusion: a segment's score is 0.75 / (60 + its dense rank) plus
0.25 / (60 + its bm25-ident rank), ranks from 1, and a segment that shares no token with the query takes no bm25-ident
term. 60 is the constant of the retrieval experiment, whose own hybrid retriever the last test compares with.

Five operations have both ranks known by hand. The embedder ranks them alder, birch, cedar, dogwood, elm. Every view has
the same number of tokens in each operation, and the three query words are each in one operation's summary, so term
frequency alone orders bm25-ident: elm (payout, 4 times), dogwood (ledger, 3 times), alder (refund, twice). Birch and
cedar hold none of them.
"""

import json

import pytest
from matching_fixtures import OrderEmbedder, write_original_views

from jsonrag.matching import Index, fuse, order_best_first
from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.provisional import Entry
from p1_retrieval.retrievers import build_retriever

DENSE_ORDER = ("/alder", "/birch", "/cedar", "/dogwood", "/elm")
QUERY = "refund ledger payout"
SUMMARIES = {
    "/elm": "payout payout payout payout jade kelp",
    "/cedar": "garnet heron indigo jasper krill lilac",
    "/alder": "refund refund fjord grove marble iris",
    "/dogwood": "ledger ledger ledger lotus maple nectar",
    "/birch": "amber basalt copper dune ember flint",
}
ACCOUNTS = {
    "openapi": "3.0.3",
    "info": {"title": "Accounts", "version": "1.0.0"},
    "paths": {
        path: {"get": {"summary": summary, "responses": {"200": {"description": "Done"}}}}
        for path, summary in SUMMARIES.items()
    },
}


@pytest.fixture(scope="module")
def accounts():
    """The retriever with every default but the embedder and the Context's shape: a ranked list of at most ten, no whole
    document, no rest unit (spec Behaviours 2, 3 and 4)."""
    return OpenAPI30Retriever(
        json.dumps(ACCOUNTS),
        embedder=OrderEmbedder(DENSE_ORDER),
        whole_document=False,
        rest_unit=False,
        result_cap=10,
    )


def list_scores(context):
    return [(result.display_name, result.score) for result in context.results]


def test_default_rank_scores_weigh_dense_075_and_bm25_ident_025(accounts):
    ranked = list_scores(accounts.retrieve(QUERY))
    assert [name for name, _ in ranked] == ["GET /alder", "GET /dogwood", "GET /elm", "GET /birch", "GET /cedar"]
    assert [score for _, score in ranked] == pytest.approx(
        [
            0.75 / (60 + 1) + 0.25 / (60 + 3),
            0.75 / (60 + 4) + 0.25 / (60 + 2),
            0.75 / (60 + 5) + 0.25 / (60 + 1),
            0.75 / (60 + 2),
            0.75 / (60 + 3),
        ],
        rel=1e-9,
    )


def test_query_that_shares_no_token_is_ranked_by_dense_alone(accounts):
    ranked = list_scores(accounts.retrieve("zebra quagga okapi"))
    assert [name for name, _ in ranked] == [f"GET {path}" for path in DENSE_ORDER]
    assert [score for _, score in ranked] == pytest.approx([0.75 / (60 + rank) for rank in (1, 2, 3, 4, 5)], rel=1e-9)


def test_dense_ranking_ignores_the_shared_tokens():
    retriever = OpenAPI30Retriever(
        json.dumps(ACCOUNTS),
        embedder=OrderEmbedder(DENSE_ORDER),
        ranking="dense",
        whole_document=False,
        rest_unit=False,
        result_cap=10,
    )
    ranked = list_scores(retriever.retrieve(QUERY))
    assert [name for name, _ in ranked] == [f"GET {path}" for path in DENSE_ORDER]
    # The cosines of 0.01 to 0.05 radians.
    assert [score for _, score in ranked] == pytest.approx([0.99995, 0.9998, 0.99955, 0.9992, 0.99875], abs=1e-6)


def test_fusion_at_equal_weight_gives_the_experiment_order_where_the_default_weight_does_not(build_original_graph):
    views = write_original_views(build_original_graph(ACCOUNTS))
    index = Index(list(views.values()), OrderEmbedder(DENSE_ORDER), None)
    original = build_retriever("hybrid", OrderEmbedder(DENSE_ORDER))
    original.index([Entry(texts=texts, filterable={}) for texts in views.values()])
    order = order_best_first(fuse(index.score_dense(QUERY), index.score_lexical(QUERY), 0.5))
    expected = [
        hit.position for hit in original.retrieve(QUERY, 5, candidates={0, 1, 2, 3, 4}, explicit=[], extracted=[])
    ]
    pointers = list(views)
    # Elm, 1/65 + 1/61, passes dogwood, 1/64 + 1/62.
    by_hand = [f"/paths/~1{name}/get" for name in ("alder", "elm", "dogwood", "birch", "cedar")]
    assert ([pointers[position] for position in order], order) == (by_hand, expected)


@pytest.mark.parametrize(
    ("ranking", "names", "scores"),
    [
        pytest.param(
            "hybrid",
            ("alder", "dogwood", "elm", "birch", "cedar"),
            [
                0.75 / (60 + 1) + 0.25 / (60 + 3),
                0.75 / (60 + 4) + 0.25 / (60 + 2),
                0.75 / (60 + 5) + 0.25 / (60 + 1),
                0.75 / (60 + 2),
                0.75 / (60 + 3),
            ],
            id="hybrid",
        ),
        # The cosines of 0.01 to 0.05 radians.
        pytest.param(
            "dense",
            ("alder", "birch", "cedar", "dogwood", "elm"),
            [0.99995, 0.9998, 0.99955, 0.9992, 0.99875],
            id="dense",
        ),
    ],
)
def test_index_rank_gives_each_segment_by_its_position_and_score(build_original_graph, ranking, names, scores):
    views = write_original_views(build_original_graph(ACCOUNTS))
    index = Index(list(views.values()), OrderEmbedder(DENSE_ORDER), None)
    ranked = index.rank(QUERY, ranking, 5)
    pointers = list(views)
    assert [pointers[segment.position] for segment in ranked] == [f"/paths/~1{name}/get" for name in names]
    assert [segment.score for segment in ranked] == pytest.approx(scores, abs=1e-6)
