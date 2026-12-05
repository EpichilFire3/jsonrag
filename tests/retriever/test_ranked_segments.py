"""A ranked segment leaves matching as one named type: each item `Index.rank` gives names its segment's position and
its rank score, never a bare score pair.

Five segments with one view text each. The embedder ranks them alder, birch, cedar, dogwood, elm, at angles of 0.01 to
0.05 radians from every query. Every view text has eight tokens and each query word is in one segment only, so term
frequency alone orders bm25-ident: elm (payout, 4 times), dogwood (ledger, 3 times), alder (refund, twice). Birch and
cedar hold none of them. The hybrid score is 0.75 / (60 + dense rank) plus 0.25 / (60 + bm25-ident rank), ranks from
1, and a segment that shares no token with the query takes no bm25-ident term.
"""

import pytest
from matching_fixtures import OrderEmbedder

from jsonrag.matching import Index

ORDER = ("/alder", "/birch", "/cedar", "/dogwood", "/elm")
QUERY = "refund ledger payout"
# Position 0 to 4, in the order of ORDER.
VIEWS = [
    ["GET /alder\nrefund refund fjord grove marble iris"],
    ["GET /birch\namber basalt copper dune ember flint"],
    ["GET /cedar\ngarnet heron indigo jasper krill lilac"],
    ["GET /dogwood\nledger ledger ledger lotus maple nectar"],
    ["GET /elm\npayout payout payout payout jade kelp"],
]


@pytest.fixture(scope="module")
def index():
    return Index(VIEWS, OrderEmbedder(ORDER), None)


@pytest.mark.parametrize(
    ("ranking", "positions", "scores"),
    [
        pytest.param(
            "hybrid",
            [0, 3, 4, 1, 2],
            [
                0.75 / (60 + 1) + 0.25 / (60 + 3),
                0.75 / (60 + 4) + 0.25 / (60 + 2),
                0.75 / (60 + 5) + 0.25 / (60 + 1),
                0.75 / (60 + 2),
                0.75 / (60 + 3),
            ],
            id="hybrid-fused-score",
        ),
        # The cosines of 0.01 to 0.05 radians.
        pytest.param("dense", [0, 1, 2, 3, 4], [0.99995, 0.9998, 0.99955, 0.9992, 0.99875], id="dense-cosine"),
    ],
)
def test_index_rank_gives_each_segment_by_its_named_position_and_score(index, ranking, positions, scores):
    ranked = index.rank(QUERY, ranking, 5)
    assert [segment.position for segment in ranked] == positions
    assert [segment.score for segment in ranked] == pytest.approx(scores, abs=1e-6)
