"""A Context fills its budget (spec Behaviour 2, the division rule of Behaviour 8).

Ranked results are added in rank order until the budget is full or the result cap is reached; the cap is 10, 20, 40 or
"until_full", and "until_full" is the shipped default. A result whose render does not fit the budget left is written as
its stub at its rank and assembly moves on; it ends when the next stub does not fit. Under "until_full" assembly is
rank-greedy whatever the division rule; with a numeric cap, equal split gives each of the k results an equal share of the
list budget (the glossary's List budget).

Each text of n words of "hello" is n o200k_base tokens (matching_fixtures.py). The order embedder ranks operations in
the order a test gives, under ranking="dense". Small operations ("Read shelf NNN") render in a few dozen tokens.
"""

import json

import pytest
from matching_fixtures import QUERY, OrderEmbedder, count, fill, find_pointer, hello, read

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.serialise import write

EMPTY = {"openapi": "3.0.3", "info": {"title": "Shelves", "version": "1.0.0"}, "paths": {}}
# 500 small operations: the whole document is far over 8,000 tokens, every render a few dozen.
SHELVES = fill(EMPTY, 500)


@pytest.fixture(scope="module")
def shelves_text():
    text = json.dumps(SHELVES)
    # Arrangement: the whole document does not fit 8,000 tokens, so the shipped whole-document setting does not apply.
    assert count(write(SHELVES)) > 8_000
    return text


def test_context_at_the_shipped_defaults_holds_more_than_10_results(shelves_text):
    results = OpenAPI30Retriever(shelves_text).retrieve(QUERY).results
    # Arrangement: the first 11 renders fit the budget.
    assert [result.is_stub for result in results[:11]] == [False] * 11
    assert len(results) > 10


@pytest.mark.parametrize("cap", [10, 20, 40], ids=["cap-10", "cap-20", "cap-40"])
def test_numeric_cap_holds_that_many_results_when_room_is_left(shelves_text, cap):
    results = OpenAPI30Retriever(shelves_text, result_cap=cap).retrieve(QUERY).results
    assert len(results) == cap


# The first-ranked operation renders in 1,500 tokens and a little; the three after it in a few dozen each.
FOREST_ORDER = ("/big", "/ash", "/birch", "/cedar")
FOREST = {
    "openapi": "3.0.3",
    "info": {"title": "Forest", "version": "1.0.0"},
    "paths": {
        "/big": read("readBig", "Read the big row", words=1500),
        "/ash": read("readAsh", "Read the ash row"),
        "/birch": read("readBirch", "Read the birch row"),
        "/cedar": read("readCedar", "Read the cedar row"),
    },
}


def test_result_whose_render_does_not_fit_is_its_stub_at_its_rank_and_assembly_continues():
    retriever = OpenAPI30Retriever(
        json.dumps(FOREST), embedder=OrderEmbedder(FOREST_ORDER), ranking="dense", rest_unit=False
    )
    # 700 tokens hold the card, the big operation's stub and three small renders, never its 1,500-token render.
    context = retriever.retrieve(QUERY, budget=700)
    assert [(result.pointers[0], result.is_stub) for result in context.results] == [
        (find_pointer("/big"), True),
        (find_pointer("/ash"), False),
        (find_pointer("/birch"), False),
        (find_pointer("/cedar"), False),
    ]


# First a render of 1,500 tokens and a little, then an operation whose summary alone is 3,000 tokens, so neither its
# render nor its stub fits what 3,000 tokens leave, then a small operation that would fit.
HEATH_ORDER = ("/ash", "/broom", "/cedar")
HEATH = {
    "openapi": "3.0.3",
    "info": {"title": "Heath", "version": "1.0.0"},
    "paths": {
        "/ash": read("readAsh", "Read the ash row", words=1500),
        "/broom": read("readBroom", hello(3000)),
        "/cedar": read("readCedar", "Read the cedar row"),
    },
}


def test_assembly_ends_when_the_next_stub_does_not_fit():
    retriever = OpenAPI30Retriever(
        json.dumps(HEATH), embedder=OrderEmbedder(HEATH_ORDER), ranking="dense", rest_unit=False
    )
    context = retriever.retrieve(QUERY, budget=3_000)
    # Arrangement: the third-ranked render would fit what is left, so only the end of assembly keeps it out.
    assert count(retriever.get(find_pointer("/cedar")).text) + 1 <= 3_000 - context.tokens
    assert [(result.pointers[0], result.is_stub) for result in context.results] == [(find_pointer("/ash"), False)]


# The first-ranked operation renders in 3,000 tokens and a little, 30 small ones follow: all fit 8,000 tokens in rank
# order, while an equal share of the list among 31 results (about 258 tokens) could not hold the first.
LARGE_FIRST_ORDER = ("/big", *(f"/filler{number:03d}" for number in range(30)))
LARGE_FIRST = fill({**EMPTY, "paths": {"/big": read("readBig", "Read the big row", words=3000)}}, 31)


@pytest.mark.parametrize("division", ["equal-split", "rank-greedy"])
def test_until_full_is_rank_greedy_whatever_the_division_rule(division):
    retriever = OpenAPI30Retriever(
        json.dumps(LARGE_FIRST),
        embedder=OrderEmbedder(LARGE_FIRST_ORDER),
        ranking="dense",
        result_cap="until_full",
        division=division,
        whole_document=False,
        rest_unit=False,
    )
    results = retriever.retrieve(QUERY).results
    assert [(result.pointers[0], result.is_stub) for result in results] == [
        (find_pointer(path), False) for path in LARGE_FIRST_ORDER
    ]


# 25 operations: the first renders in 600 tokens and a little, over a twentieth of the 8,000-token list (400), and the
# 24 others in a few dozen each.
MIDDLE_FIRST_ORDER = ("/mid", *(f"/filler{number:03d}" for number in range(24)))
MIDDLE_FIRST = fill({**EMPTY, "paths": {"/mid": read("readMid", "Read the middle row", words=600)}}, 25)


@pytest.mark.parametrize(
    ("division", "stubs"),
    [
        pytest.param("equal-split", [True] + [False] * 19, id="equal-split-first-over-its-share"),
        pytest.param("rank-greedy", [False] * 20, id="rank-greedy-first-in-full"),
    ],
)
def test_cap_20_divides_the_list_budget_by_the_division_rule(division, stubs):
    retriever = OpenAPI30Retriever(
        json.dumps(MIDDLE_FIRST),
        embedder=OrderEmbedder(MIDDLE_FIRST_ORDER),
        ranking="dense",
        result_cap=20,
        division=division,
        whole_document=False,
        rest_unit=False,
    )
    results = retriever.retrieve(QUERY).results
    assert [result.is_stub for result in results] == stubs
