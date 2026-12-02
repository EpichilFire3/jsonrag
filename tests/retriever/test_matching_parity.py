"""Default matching gives what the experiments measured (core-promotion spec, requirements 9, 11, 14, 15, 42 and 48).

The view texts, the rankings and the prompt text are compared with the experiment records' own functions on hand
documents under fake embedders. A result pruned to the 4,000-token cap, which P3 sent whole, and the results after it in
its list are exempt; the results before it are not.

The documents and the operations' sizes are described in matching_fixtures.py.
"""

import json

import pytest
from matching_fixtures import (
    GROUNDS,
    OVER_CAP_AFTER_4500_TOKENS,
    OVER_CAP_THIRD,
    QUERY,
    WITHIN_THE_CAP,
    OrderEmbedder,
    RecordingEmbedder,
    build_original_list,
    fill,
    find_pointer,
    hello,
    read,
    write_original_message,
    write_original_views,
)

from jsonrag.matching import Index, fuse, order_best_first
from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from jsonrag.provisional import Entry
from p1_retrieval.retrievers import build_retriever

TENANT = {"name": "X-Tenant", "in": "header"}
ALERT = {"type": "object", "properties": {"level": {"type": "string", "example": "critical"}}}
PATH_ID = {"name": "id", "in": "path", "required": True}

# Path-level parameters, one a reference and one the operation redeclares; an operation with nothing optional; a path
# with both characters a pointer escapes; text outside ASCII; and a request body and examples, which the full view
# leaves out.
ALERTS_3 = {
    "info": {"title": "Alert service", "version": "1.0.0"},
    "paths": {
        "/alerts/{id}": {
            "parameters": [{"$ref": "#/components/parameters/Tenant"}, {**PATH_ID, "schema": {"type": "string"}}],
            "patch": {
                "operationId": "updateAlert",
                "summary": "Update one alert",
                "description": "Changes the level of one alert.\nBelow 5\N{DEGREE SIGN}C \N{SNOWMAN} included.",
                "parameters": [
                    {**PATH_ID, "description": "The alert number", "schema": {"type": "string"}},
                    {"name": "notify", "in": "query", "example": True, "schema": {"type": "boolean"}},
                ],
                "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Alert"}}}},
                "responses": {
                    "200": {
                        "description": "The changed alert",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/Alert"},
                                "example": {"level": "critical"},
                            }
                        },
                    }
                },
            },
        },
        "/~user/alerts": {"get": {"responses": {"204": {"description": "None"}}}},
    },
    "components": {
        "parameters": {"Tenant": {**TENANT, "schema": {"type": "string"}}},
        "schemas": {"Alert": ALERT},
    },
}
ALERTS_2 = {
    "swagger": "2.0",
    "info": {"title": "Alert service", "version": "1.0.0"},
    "paths": {
        "/alerts/{id}": {
            "parameters": [{"$ref": "#/parameters/Tenant"}, {**PATH_ID, "type": "string"}],
            "put": {
                "summary": "Replace one alert",
                "parameters": [{"name": "alert", "in": "body", "schema": {"$ref": "#/definitions/Alert"}}],
                "responses": {"200": {"description": "Replaced", "examples": {"application/json": {"level": "low"}}}},
            },
        }
    },
    "parameters": {"Tenant": {**TENANT, "type": "string"}},
    "definitions": {"Alert": ALERT},
}


@pytest.mark.parametrize(
    ("retriever_class", "document"),
    [
        pytest.param(Swagger20Retriever, ALERTS_2, id="swagger-2.0"),
        pytest.param(OpenAPI30Retriever, {"openapi": "3.0.3", **ALERTS_3}, id="oas-3.0"),
        pytest.param(OpenAPI31Retriever, {"openapi": "3.1.0", **ALERTS_3}, id="oas-3.1"),
    ],
)
def test_build_embeds_the_view_texts_the_experiment_embedded(
    retriever_class, document, hash_embedder, build_original_graph, tmp_path
):
    embedder = RecordingEmbedder(hash_embedder)
    retriever_class(json.dumps(document), embedder=embedder, cache_directory=tmp_path)
    views = write_original_views(build_original_graph(document))
    assert sorted(embedder.list_texts("document")) == sorted(text for texts in views.values() for text in texts)


LARGE_GROUNDS = fill(GROUNDS, 101)
QUERIES = pytest.mark.parametrize(
    "query",
    [
        pytest.param("release a dog to its owner", id="words-of-a-summary"),
        pytest.param("compareKennelPrices", id="identifier"),
        pytest.param("zebra quagga okapi", id="no-shared-token"),
    ],
)


@pytest.fixture(scope="module")
def original_views(build_original_graph):
    """The pointer of every operation of the large grounds document and the texts P1 embedded for it."""
    return write_original_views(build_original_graph(LARGE_GROUNDS))


@pytest.fixture(scope="module")
def dense_grounds(make_hash_embedder):
    return OpenAPI30Retriever(json.dumps(LARGE_GROUNDS), embedder=make_hash_embedder(), ranking="dense")


@pytest.fixture(scope="module")
def grounds_index(original_views, make_hash_embedder):
    return Index(list(original_views.values()), make_hash_embedder(), None)


@pytest.fixture(scope="module")
def rank_originally(original_views, make_hash_embedder):
    """P1's ranking of the operations at one level of its retrievers, as (position, score)."""

    def rank(level, query, limit):
        original = build_retriever(level, make_hash_embedder())
        original.index([Entry(texts=texts, filterable={}) for texts in original_views.values()])
        candidates = set(range(len(original_views)))
        ranked = original.retrieve(query, limit, candidates=candidates, explicit=[], extracted=[])
        return [(hit.position, hit.score) for hit in ranked]

    return rank


@QUERIES
def test_dense_ranking_equals_the_experiment_ranking(query, dense_grounds, original_views, rank_originally):
    pointers = list(original_views)
    results = dense_grounds.retrieve(query).results
    expected = rank_originally("dense", query, 10)
    assert [result.pointers for result in results] == [(pointers[position],) for position, _ in expected]
    assert [result.score for result in results] == pytest.approx([score for _, score in expected], rel=1e-5)


@QUERIES
def test_bm25_ident_scores_equal_the_experiment_scores(query, grounds_index, rank_originally):
    scores = {position: score for position, score in enumerate(grounds_index.score_lexical(query)) if score > 0}
    expected = {position: score for position, score in rank_originally("bm25-ident", query, 101) if score > 0}
    assert scores == pytest.approx(expected, rel=1e-5)


@QUERIES
def test_fusion_at_equal_weight_orders_operations_as_the_experiment_hybrid(query, grounds_index, rank_originally):
    fused = fuse(grounds_index.score_dense(query), grounds_index.score_lexical(query), 0.5)
    expected = [position for position, _ in rank_originally("hybrid", query, 10)]
    assert order_best_first(fused)[:10] == expected


# Rank-greedy spends 8,000 in rank order, and every result after the first that does not fit is a stub. Equal-split gives
# each of the ten 800, and a result over its share before any expansion is a stub.
@pytest.mark.parametrize(
    ("operations", "order", "stubs"),
    [
        pytest.param(12, WITHIN_THE_CAP, [False] * 6 + [True] * 4, id="rank-greedy"),
        pytest.param(
            12,
            OVER_CAP_AFTER_4500_TOKENS,
            [False] * 2 + [True] * 8,
            id="rank-greedy-with-less-than-the-cap-left-for-reports",
        ),
        pytest.param(100, WITHIN_THE_CAP, [False] * 6 + [True] * 4, id="rank-greedy-at-100-operations"),
        pytest.param(101, WITHIN_THE_CAP, [False] * 3 + [True] * 4 + [False] * 3, id="equal-split-at-101-operations"),
        pytest.param(
            101,
            OVER_CAP_AFTER_4500_TOKENS,
            [False, True, True, False, False, True, True, True, False, False],
            id="equal-split-with-reports-over-its-share",
        ),
    ],
)
def test_prompt_text_is_the_experiment_user_message_without_its_task_line(
    operations, order, stubs, build_original_graph, tmp_path
):
    document = fill(GROUNDS, operations)
    retriever = OpenAPI30Retriever(json.dumps(document), embedder=OrderEmbedder(order), ranking="dense")
    context = retriever.retrieve(QUERY)
    expected = write_original_message(build_original_graph(document), order, tmp_path)
    assert (context.text, [result.is_stub for result in context.results]) == (expected, stubs)


def test_over_cap_result_is_a_stub_when_only_its_pruned_tree_fits_what_is_left(build_original_graph, tmp_path):
    # Three strings of 1,400 tokens are over the cap together, and a tree without one of them is well under it. Cedar
    # and elm, ranked before, leave fewer than 3,600 of the 8,000.
    reports = read("readPlacementReport", "Read the yearly placement report")
    reports["get"]["parameters"] = [
        {"name": name, "in": "query", "description": hello(1400), "schema": {"type": "string"}}
        for name in ("year", "region", "breed")
    ]
    document = {**GROUNDS, "paths": {**GROUNDS["paths"], "/reports": reports}}

    def retrieve(order):
        return OpenAPI30Retriever(json.dumps(document), embedder=OrderEmbedder(order), ranking="dense").retrieve(QUERY)

    context = retrieve(OVER_CAP_AFTER_4500_TOKENS)
    expected = write_original_message(build_original_graph(document), OVER_CAP_AFTER_4500_TOKENS, tmp_path)
    assert (context.text, [result.is_stub for result in context.results]) == (expected, [False] * 2 + [True] * 8)
    # Ranked first, with all 8,000 left, the same operation is its pruned tree, and that tree would have fit above.
    pruned = retrieve(("/reports",)).results[0]
    left = 8000 - sum(result.tokens for result in context.results)
    assert (pruned.pointers, pruned.is_pruned) == ((find_pointer("/reports"),), True)
    assert pruned.tokens < left < 4000


@pytest.fixture(scope="module")
def over_cap(build_original_graph, tmp_path_factory):
    """The Context whose third result is over the cap, P3's entries for the same ranking and P3's user message."""
    retriever = OpenAPI30Retriever(json.dumps(GROUNDS), embedder=OrderEmbedder(OVER_CAP_THIRD), ranking="dense")
    graph = build_original_graph(GROUNDS)
    entries = build_original_list(graph, OVER_CAP_THIRD).entries(QUERY)
    message = write_original_message(graph, OVER_CAP_THIRD, tmp_path_factory.mktemp("p3"))
    return retriever.retrieve(QUERY), entries, message


def test_prompt_text_before_a_pruned_result_is_the_experiment_text(over_cap):
    context, entries, message = over_cap
    before, whole, _after = message.partition(entries[2].text)
    # P3 sent the third result whole.
    assert (hello(4500) in whole, context.text.startswith(before)) == (True, True)


def test_only_the_result_over_the_cap_is_marked_as_pruned(over_cap):
    context, _entries, _message = over_cap
    assert [result.is_pruned for result in context.results] == [False, False, True] + [False] * 7


def test_pruned_result_in_a_list_is_a_tree_that_fits_the_cap(over_cap):
    pruned = over_cap[0].results[2]
    assert (pruned.value["operationId"], pruned.value["description"].startswith(hello(3000)), pruned.is_stub) == (
        "readPlacementReport",
        True,
        False,
    )
    assert pruned.tokens <= 4000


def test_results_after_a_pruned_result_keep_their_rank_order(over_cap):
    pointers = [result.pointers for result in over_cap[0].results]
    assert pointers == [(find_pointer(path),) for path in OVER_CAP_THIRD]
