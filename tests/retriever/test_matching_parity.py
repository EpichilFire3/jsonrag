"""Default matching gives what the experiments measured.

The view texts, the rankings and the prompt text are compared with the experiment records' own functions on hand
documents under fake embedders. A result pruned to the 4,000-token cap, which the experiment sent whole, and the results
after it in its list are exempt; the results before it are not.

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
    expect_render,
    fill,
    find_pointer,
    hello,
    list_original_ids,
    read,
    read_render,
    write_original_message,
    write_original_views,
)

from jsonrag.matching import Index, fuse, order_best_first
from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from jsonrag.provisional import Entry
from p1_retrieval.retrievers import build_retriever
from p3_agent.lists import format_stub, render_default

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
    embedded = embedder.list_texts("document")
    # The operations' view texts are the experiment's; the rest-of-document unit is on by default and its root is no
    # operation (spec Behaviour 4), so one more text is embedded, the rest unit's, whose first line is
    # "rest of document". The spec fixes no place for it in the embedding order.
    rest_texts = [text for text in embedded if text.partition("\n")[0] == "rest of document"]
    operation_texts = [text for text in embedded if text.partition("\n")[0] != "rest of document"]
    assert len(rest_texts) == 1
    assert sorted(operation_texts) == sorted(text for texts in views.values() for text in texts)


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
    """The pointer of every operation of the large grounds document and the texts the experiment embedded for it."""
    return write_original_views(build_original_graph(LARGE_GROUNDS))


# The shape the experiments measured: a numeric cap of ten, the division by the size rule, no whole document and no rest
# unit (spec Behaviours 2, 3 and 4 make each a setting).
RANKED_LIST = {"result_cap": 10, "whole_document": False, "rest_unit": False}


def split_message(message, entries):
    """The experiment's user message as the text before its list (the card and the blank line) and its list."""
    listed = "\n".join(entry.text for entry in entries)
    assert message.endswith(listed)
    return message[: len(message) - len(listed)], listed


def read_prompt_text(context, entries, message, order, texts):
    """The prompt text read against the experiment's user message (spec Behaviour 1).

    The triple is whether the text is the message's card and blank line followed by the results one per line, each
    result read against the experiment's text for it (`texts`, in rank order) by read_render, and whether each result is
    a stub.
    """
    before, _listed = split_message(message, entries)
    pointers = [find_pointer(path) for path in order]
    return (
        context.text == before + "\n".join(result.text for result in context.results),
        [read_render(result.text, text, pointer) for result, text, pointer in zip(context.results, texts, pointers)],
        [result.is_stub for result in context.results],
    )


def expect_prompt_text(texts, stubs):
    """What read_prompt_text gives for the experiment's texts with the id in each header, and the stubs given."""
    return (True, [expect_render(text) for text in texts], stubs)


def write_filled_texts(graph, order, stubs):
    """The experiment's text for each result as the fill rule writes it: its stub line where it is a stub, its default
    render where it is whole (spec Behaviour 2)."""
    return [
        format_stub(graph, operation) if stub else render_default(graph, operation).text
        for operation, stub in zip(list_original_ids(order), stubs, strict=True)
    ]


@pytest.fixture(scope="module")
def dense_grounds(make_hash_embedder):
    return OpenAPI30Retriever(json.dumps(LARGE_GROUNDS), embedder=make_hash_embedder(), ranking="dense", **RANKED_LIST)


@pytest.fixture(scope="module")
def grounds_index(original_views, make_hash_embedder):
    return Index(list(original_views.values()), make_hash_embedder(), None)


@pytest.fixture(scope="module")
def rank_originally(original_views, make_hash_embedder):
    """The experiment's ranking of the operations at one level of its retrievers, as (position, score)."""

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


# Rank-greedy spends 8,000 in rank order by the fill rule (spec Behaviour 2): a result whose render does not fit what is
# left is its stub, assembly moves on down the ranking, and no stub is reserved. Within the cap, dogwood, cedar (3,000),
# alder, birch (900), elm and fir (1,400 each) leave under 1,000, so ginkgo (1,400) is its stub and the small hazel, ivy
# and juniper after it are whole. With cedar and elm first, under 3,600 is left and reports, over the cap, is its stub
# (test_over_cap_result_is_a_stub_when_only_its_pruned_tree_fits_what_is_left); dogwood, alder, birch and fir then leave
# under 1,000, so ginkgo is its stub and hazel and ivy are whole. Equal-split gives each of the ten 800, and a result over
# its share before any expansion is a stub; its results are the experiment's list.
@pytest.mark.parametrize(
    ("operations", "order", "stubs", "division"),
    [
        pytest.param(12, WITHIN_THE_CAP, [False] * 6 + [True] + [False] * 3, "rank-greedy", id="rank-greedy"),
        pytest.param(
            12,
            OVER_CAP_AFTER_4500_TOKENS,
            [False, False, True, False, False, False, False, True, False, False],
            "rank-greedy",
            id="rank-greedy-with-less-than-the-cap-left-for-reports",
        ),
        pytest.param(
            100, WITHIN_THE_CAP, [False] * 6 + [True] + [False] * 3, "rank-greedy", id="rank-greedy-at-100-operations"
        ),
        pytest.param(
            101,
            WITHIN_THE_CAP,
            [False] * 3 + [True] * 4 + [False] * 3,
            "equal-split",
            id="equal-split-at-101-operations",
        ),
        pytest.param(
            101,
            OVER_CAP_AFTER_4500_TOKENS,
            [False, True, True, False, False, True, True, True, False, False],
            "equal-split",
            id="equal-split-with-reports-over-its-share",
        ),
    ],
)
def test_prompt_text_is_the_experiment_user_message_without_its_task_line(
    operations, order, stubs, division, build_original_graph, tmp_path
):
    document = fill(GROUNDS, operations)
    retriever = OpenAPI30Retriever(json.dumps(document), embedder=OrderEmbedder(order), ranking="dense", **RANKED_LIST)
    context = retriever.retrieve(QUERY)
    graph = build_original_graph(document)
    expected = write_original_message(graph, order, tmp_path)
    entries = build_original_list(graph, order).entries(QUERY)
    if division == "rank-greedy":
        texts = write_filled_texts(graph, order, stubs)
    else:
        texts = [entry.text for entry in entries]
    assert read_prompt_text(context, entries, expected, order, texts) == expect_prompt_text(texts, stubs)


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
        return OpenAPI30Retriever(
            json.dumps(document), embedder=OrderEmbedder(order), ranking="dense", **RANKED_LIST
        ).retrieve(QUERY)

    context = retrieve(OVER_CAP_AFTER_4500_TOKENS)
    graph = build_original_graph(document)
    expected = write_original_message(graph, OVER_CAP_AFTER_4500_TOKENS, tmp_path)
    entries = build_original_list(graph, OVER_CAP_AFTER_4500_TOKENS).entries(QUERY)
    # Reports is its stub and assembly moves on (spec Behaviour 2): dogwood, alder, birch and fir then leave under 1,000,
    # so ginkgo (1,400) is its stub and hazel and ivy are whole.
    stubs = [False, False, True, False, False, False, False, True, False, False]
    texts = write_filled_texts(graph, OVER_CAP_AFTER_4500_TOKENS, stubs)
    assert read_prompt_text(context, entries, expected, OVER_CAP_AFTER_4500_TOKENS, texts) == expect_prompt_text(
        texts, stubs
    )
    # Ranked first, with all 8,000 left, the same operation is its pruned tree, and that tree would have fit in what
    # cedar and elm, ranked before it, left.
    pruned = retrieve(("/reports",)).results[0]
    left = 8000 - sum(result.tokens for result in context.results[:2])
    assert (pruned.pointers, pruned.is_pruned) == ((find_pointer("/reports"),), True)
    assert pruned.tokens < left < 4000


@pytest.fixture(scope="module")
def over_cap(build_original_graph, tmp_path_factory):
    """The Context whose third result is over the cap, and the experiment's entries and user message for its ranking."""
    retriever = OpenAPI30Retriever(
        json.dumps(GROUNDS), embedder=OrderEmbedder(OVER_CAP_THIRD), ranking="dense", **RANKED_LIST
    )
    graph = build_original_graph(GROUNDS)
    entries = build_original_list(graph, OVER_CAP_THIRD).entries(QUERY)
    message = write_original_message(graph, OVER_CAP_THIRD, tmp_path_factory.mktemp("p3"))
    return retriever.retrieve(QUERY), entries, message


def test_prompt_text_before_a_pruned_result_is_the_experiment_text(over_cap):
    context, entries, message = over_cap
    card, _listed = split_message(message, entries)
    # The experiment sent the third result whole.
    assert hello(4500) in entries[2].text
    # Before it, the card and blank line, then the first two results, each the experiment's entry with the id in its
    # header (spec Behaviour 1).
    first_two = context.results[:2]
    pointers = [find_pointer(path) for path in OVER_CAP_THIRD[:2]]
    assert (
        context.text.startswith(card + "".join(f"{result.text}\n" for result in first_two)),
        [read_render(result.text, entry.text, pointer) for result, entry, pointer in zip(first_two, entries, pointers)],
    ) == (True, [expect_render(entry.text) for entry in entries[:2]])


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
