"""A budget caps the whole prompt text.

The card, the blank line after it and the line break between two results count against it, one token each break. The
division rule gets what is left. Results are dropped, lowest-ranked first, only when one-line stubs for all of them do not
fit. Every expected size is the sum of the experiment records' own card and the stubs and renders as the Context writes
them, each checked to be the record's text with the unit's id in its header (spec Behaviour 1), counted in o200k_base.

YARD has five operations of 300 tokens and a little, and the first-ranked one has the longest stub. Its summaries end in
letters, so a stub and the line break after it are never one token. The grounds document is described in
matching_fixtures.py.
"""

import json
from types import SimpleNamespace

import pytest
from matching_fixtures import (
    GROUNDS,
    OVER_CAP_THIRD,
    QUERY,
    WITHIN_THE_CAP,
    OrderEmbedder,
    count,
    expect_render,
    fill,
    find_pointer,
    list_original_ids,
    read,
    read_render,
)

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from p3_agent.lists import build_list, format_stub, render_default
from p3_agent.spec_card import build_spec_card

YARD_ORDER = ("/oak", "/pine", "/rowan", "/spruce", "/willow")
YARD = {
    "openapi": "3.0.3",
    "info": {"title": "Yard", "version": "1.0.0"},
    "paths": {
        "/willow": read("readWillow", "Read the willow row", words=300),
        "/spruce": read("readSpruce", "Read the spruce row", words=300),
        "/rowan": read("readRowan", "Read the rowan row", words=300),
        "/pine": read("readPine", "Read the pine row", words=300),
        "/oak": read("readOak", "Read the oak row with every tree planted in it since the yard was opened", words=300),
    },
}


# The ranked-list shape these cases were written for: a numeric cap of ten, no whole document, no rest unit (spec
# Behaviours 2, 3 and 4 make each a setting).
RANKED_LIST = {"result_cap": 10, "whole_document": False, "rest_unit": False}


def sum_tokens(card, entries):
    """The card, the blank line, and the entries' token counts with one line break between two."""
    return count(card) + 1 + sum(entries) + len(entries) - 1


@pytest.fixture(scope="module")
def yard(build_original_graph):
    """The retriever, the tokens of the card, and the budget that holds the card and n results as stubs or as renders.

    A stub and a render carry the unit's id (spec Behaviour 1), so the sizes are those of the stubs and renders as the
    Context writes them: each is checked first to be the experiment record's text with the id in its header.
    """
    graph = build_original_graph(YARD)
    card = build_spec_card(graph)
    ids = list_original_ids(YARD_ORDER)
    pointers = [find_pointer(path) for path in YARD_ORDER]
    original_stubs = [format_stub(graph, operation) for operation in ids]
    original_renders = [render_default(graph, operation).text for operation in ids]
    retriever = OpenAPI30Retriever(json.dumps(YARD), embedder=OrderEmbedder(YARD_ORDER), ranking="dense", **RANKED_LIST)
    # Room for the five experiment stubs, their ids and a few tokens more, and far short of any render of 300 tokens.
    id_tokens = sum(count(f" {pointer}") for pointer in pointers)
    all_stubs = sum_tokens(card, [count(stub) for stub in original_stubs]) + id_tokens + 30
    stubs = [result.text for result in retriever.retrieve(QUERY, budget=all_stubs).results]
    assert [
        read_render(stub, original, pointer) for stub, original, pointer in zip(stubs, original_stubs, pointers)
    ] == [(True, "")] * 5
    renders = [result.text for result in retriever.retrieve(QUERY, budget=60_000).results]
    assert [
        read_render(render, original, pointer) for render, original, pointer in zip(renders, original_renders, pointers)
    ] == [expect_render(original) for original in original_renders]
    stub_tokens = [count(stub) for stub in stubs]
    render_tokens = [count(render) for render in renders]
    return SimpleNamespace(
        retriever=retriever,
        card_tokens=count(card),
        stubs=stubs,
        hold_stubs=lambda number: sum_tokens(card, stub_tokens[:number]),
        all_renders=sum_tokens(card, render_tokens),
    )


@pytest.mark.parametrize(
    ("holds", "short", "kept"),
    [
        pytest.param(1, 0, 1, id="the-minimum-holds-one"),
        pytest.param(3, 0, 3, id="exactly-three"),
        pytest.param(4, 1, 3, id="one-token-short-of-four"),
        pytest.param(4, 0, 4, id="exactly-four"),
        pytest.param(5, 0, 5, id="all-five"),
    ],
)
def test_lowest_ranked_results_are_dropped_until_the_stubs_of_the_rest_fit(yard, holds, short, kept):
    budget = yard.hold_stubs(holds) - short
    context = yard.retriever.retrieve(QUERY, budget=budget)
    assert [(result.text, result.is_stub) for result in context.results] == [(stub, True) for stub in yard.stubs[:kept]]
    assert context.tokens <= budget


def test_dropped_results_are_left_out_of_the_prompt_text(yard):
    context = yard.retriever.retrieve(QUERY, budget=yard.hold_stubs(3))
    assert context.text.split("\n\n")[-1].split("\n") == yard.stubs[:3]


def test_budget_one_below_the_minimum_is_refused_naming_the_minimum(yard):
    minimum = yard.hold_stubs(1)
    with pytest.raises(ValueError, match=rf"\b{minimum}\b"):
        yard.retriever.retrieve(QUERY, budget=minimum - 1)


def test_budget_of_zero_is_refused_rather_than_read_as_omitted(yard):
    with pytest.raises(ValueError, match=rf"\b{yard.hold_stubs(1)}\b"):
        yard.retriever.retrieve(QUERY, budget=0)


@pytest.mark.parametrize(
    ("short", "stubs"),
    [
        pytest.param(0, [False] * 5, id="renders-fill-the-budget"),
        pytest.param(1, [False] * 4 + [True], id="one-token-short"),
    ],
)
def test_renders_may_fill_the_budget_left_by_the_card_and_the_separators(yard, short, stubs):
    budget = yard.all_renders - short
    context = yard.retriever.retrieve(QUERY, budget=budget)
    assert [result.is_stub for result in context.results] == stubs
    assert context.tokens <= budget


def build_yard(**arguments):
    return OpenAPI30Retriever(
        json.dumps(YARD), embedder=OrderEmbedder(YARD_ORDER), ranking="dense", **RANKED_LIST, **arguments
    )


@pytest.mark.parametrize("below", ["by-one", "zero"])
def test_constructor_refuses_a_budget_below_the_card_naming_its_tokens(yard, below):
    budget = {"by-one": yard.card_tokens - 1, "zero": 0}[below]
    with pytest.raises(ValueError, match=rf"\b{yard.card_tokens}\b"):
        build_yard(budget=budget)


def test_constructor_accepts_a_budget_of_the_card_and_retrieve_refuses_it(yard):
    retriever = build_yard(budget=yard.card_tokens)
    with pytest.raises(ValueError, match=rf"\b{yard.hold_stubs(1)}\b"):
        retriever.retrieve(QUERY)


def test_constructor_budget_is_the_default_of_retrieve(yard):
    context = build_yard(budget=yard.hold_stubs(3)).retrieve(QUERY)
    assert [result.text for result in context.results] == yard.stubs[:3]


def test_budget_given_to_retrieve_overrides_the_constructors(yard):
    context = build_yard(budget=yard.hold_stubs(3)).retrieve(QUERY, budget=yard.all_renders)
    assert [result.is_stub for result in context.results] == [False] * 5


def fill_by_rank(budget, renders, stubs):
    """Whether each result is a stub under the fill rule (spec Behaviour 2), over the list budget and the sizes given.

    Whole renders are added in rank order; a render that does not fit what is left is written as its stub and assembly
    moves on; assembly ends when the next stub does not fit. No stub is reserved. Each line break between two results
    costs one token.
    """
    left = budget
    written = []
    for render, stub in zip(renders, stubs, strict=True):
        separator = 1 if written else 0
        if render + separator <= left:
            written.append(False)
            left -= render + separator
        elif stub + separator <= left:
            written.append(True)
            left -= stub + separator
        else:
            break
    return written


@pytest.mark.parametrize(
    ("operations", "budget", "rule"),
    [
        pytest.param(12, 4_000, "rank-greedy", id="rank-greedy"),
        pytest.param(101, 12_000, "equal-split", id="equal-split"),
    ],
)
def test_division_rule_gets_the_budget_less_the_card_and_the_separators(operations, budget, rule, build_original_graph):
    document = fill(GROUNDS, operations)
    graph = build_original_graph(document)
    card_tokens = count(build_spec_card(graph))
    ids = list_original_ids(WITHIN_THE_CAP)
    pointers = [find_pointer(path) for path in WITHIN_THE_CAP]
    retriever = OpenAPI30Retriever(
        json.dumps(document), embedder=OrderEmbedder(WITHIN_THE_CAP), ranking="dense", **RANKED_LIST
    )
    if rule == "rank-greedy":
        # The sizes as the Context writes them (spec Behaviour 1): the renders under a budget that holds all ten whole,
        # each checked to be the experiment's render with the id in its header, and the experiment's stubs with the id.
        original_renders = [render_default(graph, operation).text for operation in ids]
        roomy = retriever.retrieve(QUERY, budget=60_000).results
        assert [
            (read_render(result.text, original, pointer), result.is_stub)
            for result, original, pointer in zip(roomy, original_renders, pointers, strict=True)
        ] == [(expect_render(original), False) for original in original_renders]
        original_stubs = [format_stub(graph, operation) for operation in ids]
        stub_tokens = [count(stub) + count(f" {pointer}") for stub, pointer in zip(original_stubs, pointers)]
        # The budget less the card and the blank line after it is what the fill rule spends.
        stubs = fill_by_rank(budget - card_tokens - 1, [result.tokens for result in roomy], stub_tokens)
        # The arrangement: the budget binds, and a result after a stub is whole again (assembly moves on).
        assert True in stubs and False in stubs[stubs.index(True) :]
        expected = [
            stub if is_stub else render for render, stub, is_stub in zip(original_renders, original_stubs, stubs)
        ]
    else:
        # One blank line, and nine line breaks between ten results; equal split divides the list budget among the cap's
        # results.
        list_budget = budget - card_tokens - 10
        expected = [entry.text for entry in build_list(graph, ids, list_budget, rule)]
    context = retriever.retrieve(QUERY, budget=budget)
    # Each result is the experiment's text for it with the unit's id in its header (spec Behaviour 1).
    assert (
        len(context.results),
        [read_render(result.text, text, pointer) for result, text, pointer in zip(context.results, expected, pointers)],
    ) == (len(expected), [expect_render(text) for text in expected])
    assert context.tokens <= budget


# Either rule has far more than 4,000 tokens for each result.
@pytest.mark.parametrize("operations", [pytest.param(12, id="rank-greedy"), pytest.param(101, id="equal-split")])
def test_results_are_capped_at_4000_tokens_under_a_larger_budget(operations):
    document = fill(GROUNDS, operations)
    retriever = OpenAPI30Retriever(
        json.dumps(document), embedder=OrderEmbedder(OVER_CAP_THIRD), ranking="dense", **RANKED_LIST
    )
    results = retriever.retrieve(QUERY, budget=60_000).results
    assert [result.is_pruned for result in results] == [False, False, True] + [False] * 7
    assert [result.is_stub for result in results] == [False] * 10
    assert max(result.tokens for result in results) <= 4_000


def test_equal_split_turns_renders_into_stubs_from_the_lowest_ranked_up_when_a_stub_is_over_its_share(
    build_original_graph,
):
    # The first result's stub is about 300 tokens and its share about 60; the nine others are renders within theirs. The
    # budget is one token short of that stub and the nine renders.
    summary = " ".join(["hello"] * 300)
    long_first = {**YARD, "paths": {"/long": read("readLong", summary)}}
    document = fill(long_first, 101)
    order = ["/long", *(f"/filler{number:03d}" for number in range(9))]
    graph = build_original_graph(document)
    card = build_spec_card(graph)
    pointers = [find_pointer(path) for path in order]
    first, *others = list_original_ids(order)
    original_stub = format_stub(graph, first)
    original_renders = [render_default(graph, operation).text for operation in others]
    retriever = OpenAPI30Retriever(json.dumps(document), embedder=OrderEmbedder(order), ranking="dense", **RANKED_LIST)
    # A stub and a render carry the unit's id (spec Behaviour 1), so the sizes are those the Context writes. A budget a
    # little over the experiment's sizes, ids included, gives the same shape: the first a stub, the nine others renders,
    # each the experiment's text with the id in its header.
    roomy = sum_tokens(card, [count(original_stub), *map(count, original_renders)])
    roomy += sum(count(f" {pointer}") for pointer in pointers) + 10
    written = retriever.retrieve(QUERY, budget=roomy).results
    assert [
        (read_render(result.text, original, pointer), result.is_stub)
        for result, original, pointer in zip(written, [original_stub, *original_renders], pointers)
    ] == [((True, ""), True), *((expect_render(render), False) for render in original_renders)]
    budget = sum_tokens(card, [count(result.text) for result in written]) - 1
    context = retriever.retrieve(QUERY, budget=budget)
    assert [(result.pointers[0], result.is_stub) for result in context.results] == list(
        zip(map(find_pointer, order), [True, *[False] * 8, True], strict=True)
    )
    assert context.tokens <= budget
