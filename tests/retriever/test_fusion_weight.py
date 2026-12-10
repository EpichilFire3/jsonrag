"""The fusion weight of hybrid ranking is a retriever setting with the values 0.5 and 0.75 (spec item 8). At 0.5 the
dense and bm25-ident orders are fused at equal weight; any other value is refused.

Every summary has six words and every path one, so term frequency alone orders bm25-ident, and OrderEmbedder fixes the
dense order by path. In PAIRED the two ranks of alder and birch are swapped: dense puts alder first and birch second,
bm25-ident puts birch (refund three times) first and alder (twice) second. Fused at equal weight the two take the same
score, whatever the rank constant; at any weight that favours one order they do not.

ACCOUNTS has five operations with distinct ranks: dense alder, birch, cedar, dogwood, elm; bm25-ident elm (payout, 4
times), dogwood (ledger, 3 times), alder (refund, twice). At equal weight elm (dense 5, bm25 1) passes dogwood (dense 4,
bm25 2) for any rank constant, since 1/(k+1) - 1/(k+2) exceeds 1/(k+4) - 1/(k+5); at the shipped 0.75 dogwood stays
ahead.

Every retriever is built with the ranked-list shape: no whole document, no rest unit, at most ten results.
"""

import json

import pytest
from matching_fixtures import OrderEmbedder, RecordingEmbedder

from jsonrag.openapi_retrievers import OpenAPI30Retriever


def describe(summaries):
    return {
        "openapi": "3.0.3",
        "info": {"title": "Accounts", "version": "1.0.0"},
        "paths": {
            path: {"get": {"summary": summary, "responses": {"200": {"description": "Done"}}}}
            for path, summary in summaries.items()
        },
    }


PAIRED_ORDER = ("/alder", "/birch", "/cedar", "/dogwood")
PAIRED = describe(
    {
        "/cedar": "amber basalt copper dune ember flint",
        "/birch": "refund refund refund lotus maple nectar",
        "/dogwood": "garnet heron indigo jasper krill lilac",
        "/alder": "refund refund fjord grove marble iris",
    }
)
ACCOUNTS_ORDER = ("/alder", "/birch", "/cedar", "/dogwood", "/elm")
ACCOUNTS = describe(
    {
        "/elm": "payout payout payout payout jade kelp",
        "/cedar": "garnet heron indigo jasper krill lilac",
        "/alder": "refund refund fjord grove marble iris",
        "/dogwood": "ledger ledger ledger lotus maple nectar",
        "/birch": "amber basalt copper dune ember flint",
    }
)


def build(document, order, directory, **options):
    return OpenAPI30Retriever(
        json.dumps(document),
        embedder=OrderEmbedder(order),
        cache_directory=directory,
        whole_document=False,
        rest_unit=False,
        result_cap=10,
        **options,
    )


def list_scores(context):
    return [(result.display_name, result.score) for result in context.results]


def test_equal_fusion_weight_gives_swapped_ranks_equal_scores(tmp_path):
    # The arrangement: bm25-ident puts birch before alder, the reverse of the dense order. A lexical build takes no
    # embedder.
    lexical = OpenAPI30Retriever(
        json.dumps(PAIRED), ranking="lexical", whole_document=False, rest_unit=False, result_cap=10
    ).retrieve("refund")
    assert [name for name, _ in list_scores(lexical)][:2] == ["GET /birch", "GET /alder"]

    fused = dict(list_scores(build(PAIRED, PAIRED_ORDER, tmp_path / "fused", fusion_weight=0.5).retrieve("refund")))
    assert fused["GET /alder"] == pytest.approx(fused["GET /birch"], rel=1e-9), fused


def test_equal_fusion_weight_orders_units_by_both_ranks_alike(tmp_path):
    ranked = list_scores(build(ACCOUNTS, ACCOUNTS_ORDER, tmp_path, fusion_weight=0.5).retrieve("refund ledger payout"))
    assert [name for name, _ in ranked] == ["GET /alder", "GET /elm", "GET /dogwood", "GET /birch", "GET /cedar"]


@pytest.mark.parametrize(
    "weight",
    [
        pytest.param(0.6, id="between-the-values"),
        pytest.param(1.0, id="dense-alone"),
        pytest.param(0.25, id="bm25-share"),
    ],
)
def test_fusion_weight_other_than_the_two_values_is_refused_before_anything_is_embedded(
    hash_embedder, tmp_path, weight
):
    embedder = RecordingEmbedder(hash_embedder)
    with pytest.raises(ValueError, match=r"(?i)fusion[_ ]weight"):
        OpenAPI30Retriever(json.dumps(ACCOUNTS), embedder=embedder, cache_directory=tmp_path, fusion_weight=weight)
    written = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert (embedder.calls, written) == ([], [])
