"""A budget caps the whole prompt text (core-promotion spec, requirements 13, 14, 36, 47 and 48).

The card, the blank line after it and the line break between two results count against it, one token each break. The
division rule gets what is left. Results are dropped, lowest-ranked first, only when one-line stubs for all of them do not
fit. Every expected size is the sum of the experiment records' own card, stubs and renders, counted in o200k_base.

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
    fill,
    find_pointer,
    list_original_ids,
    read,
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


def sum_tokens(card, entries):
    """The card, the blank line, and the entries' token counts with one line break between two."""
    return count(card) + 1 + sum(entries) + len(entries) - 1


@pytest.fixture(scope="module")
def yard(build_original_graph):
    """The retriever, the tokens of the card, and the budget that holds the card and n results as stubs or as renders."""
    graph = build_original_graph(YARD)
    card = build_spec_card(graph)
    ids = list_original_ids(YARD_ORDER)
    stubs = [format_stub(graph, operation) for operation in ids]
    stub_tokens = [count(stub) for stub in stubs]
    render_tokens = [render_default(graph, operation).tokens for operation in ids]
    return SimpleNamespace(
        retriever=OpenAPI30Retriever(json.dumps(YARD), embedder=OrderEmbedder(YARD_ORDER), ranking="dense"),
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
    return OpenAPI30Retriever(json.dumps(YARD), embedder=OrderEmbedder(YARD_ORDER), ranking="dense", **arguments)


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
    # One blank line, and nine line breaks between ten results.
    list_budget = budget - count(build_spec_card(graph)) - 10
    entries = build_list(graph, list_original_ids(WITHIN_THE_CAP), list_budget, rule)
    retriever = OpenAPI30Retriever(json.dumps(document), embedder=OrderEmbedder(WITHIN_THE_CAP), ranking="dense")
    context = retriever.retrieve(QUERY, budget=budget)
    assert [result.text for result in context.results] == [entry.text for entry in entries]
    assert context.tokens <= budget


# Either rule has far more than 4,000 tokens for each result.
@pytest.mark.parametrize("operations", [pytest.param(12, id="rank-greedy"), pytest.param(101, id="equal-split")])
def test_results_are_capped_at_4000_tokens_under_a_larger_budget(operations):
    document = fill(GROUNDS, operations)
    retriever = OpenAPI30Retriever(json.dumps(document), embedder=OrderEmbedder(OVER_CAP_THIRD), ranking="dense")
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
    first, *others = list_original_ids(order)
    sizes = [count(format_stub(graph, first)), *(render_default(graph, operation).tokens for operation in others)]
    budget = sum_tokens(build_spec_card(graph), sizes) - 1
    retriever = OpenAPI30Retriever(json.dumps(document), embedder=OrderEmbedder(order), ranking="dense")
    context = retriever.retrieve(QUERY, budget=budget)
    assert [(result.pointers[0], result.is_stub) for result in context.results] == list(
        zip(map(find_pointer, order), [True, *[False] * 8, True], strict=True)
    )
    assert context.tokens <= budget
