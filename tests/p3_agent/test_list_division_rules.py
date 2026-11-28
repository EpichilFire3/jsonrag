"""A list built under a list budget by one division rule (.epf3/spec/p3-agent-card.md, Behaviour 5 and 12; ticket #101
criteria 2 and 3).

Rank-greedy: results in rank order, each rendered up to the per-result budget (4k), until the list budget is spent; the
remaining results appear as one-line stubs (method, path, summary). Equal split: each of k = 10 results gets an equal
share of the list budget. A list holds the top 10 of the ranking, in rank order. The list budgets are 4k, 8k and 16k,
4,000, 8,000 and 16,000 o200k_base tokens (ledger ruling R2). Once a result does not fit what is left, it and every
later result is a stub (ledger ruling R4). An entry whose render is None is a stub.

The hand document is built through the real OpenAPI adapter; each long text is words of "hello", one o200k_base token
each (tests/p2_assembly/test_budgeted_renders.py).

- big1 to big6 each hold 1,400 words in their own description and no reference, so each renders at 1,400 tokens and a
  little more: two fit 4,000 and a third does not; five fit 8,000 and a sixth does not (6 x 1,400 = 8,400).
- small01 to small12 each hold a few words.
- lead references LeadWrapper, small, which references LeadDetail, 3,000 words: its whole expansion is about 3,050
  tokens, under the 4k per-result budget and over a 1,600 share (16,000 / 10).
- second references SecondWrapper, small, which references SecondDetail, 1,000 words: its whole expansion is about
  1,050 tokens, under a 1,600 share and over an 800 share (8,000 / 10).
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p3_agent.lists import build_list, format_stub, render_share

NAME = "kennel-groups.json"
SHA = "8d2e4f6a1b3c5d7e9f0a2b4c6d8e0f1a3b5c7d9e1f2a4b6c8d0e2f3a5b7c9d1e"
BIG_WORDS = ["one", "two", "three", "four", "five", "six"]


def hello(words):
    """A text of the given number of words of "hello", one o200k_base token each."""
    return " ".join(["hello"] * words)


def operation_id(path, method="get"):
    """The id of the operation at path and method in the hand document (ledger ruling R1)."""
    return f"{NAME}#/paths/{path.replace('/', '~1')}/{method}"


BIG = {number: operation_id(f"/big{number}") for number in range(1, 7)}
SMALL = {number: operation_id(f"/small{number:02d}") for number in range(1, 13)}
LEAD = operation_id("/lead")
SECOND = operation_id("/second")


def referencing(operation, summary, component):
    """A GET operation whose 200 response references the component named."""
    return {
        "operationId": operation,
        "summary": summary,
        "responses": {
            "200": {
                "description": "ok",
                "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{component}"}}},
            }
        },
    }


def wrapper(notes, component):
    """A small object schema with notes of its own and one property referencing the component named."""
    return {
        "type": "object",
        "properties": {
            "notes": {"type": "string", "description": notes},
            "detail": {"$ref": f"#/components/schemas/{component}"},
        },
    }


DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Groups", "version": "1.0.0"},
    "paths": {
        **{
            f"/big{number}": {
                "get": {
                    "operationId": f"listBig{number}",
                    "summary": f"Big group {BIG_WORDS[number - 1]}",
                    "description": hello(1400),
                    "responses": {"200": {"description": "ok"}},
                }
            }
            for number in range(1, 7)
        },
        **{
            f"/small{number:02d}": {
                "get": {
                    "operationId": f"listSmall{number:02d}",
                    "summary": f"Small group {number:02d}",
                    "description": "Short notes",
                    "responses": {"200": {"description": "ok"}},
                }
            }
            for number in range(1, 13)
        },
        "/lead": {"get": referencing("getLead", "Read the lead", "LeadWrapper")},
        "/second": {"get": referencing("getSecond", "Read the second", "SecondWrapper")},
    },
    "components": {
        "schemas": {
            "LeadWrapper": wrapper("Lead notes", "LeadDetail"),
            "LeadDetail": {"type": "string", "description": hello(3000)},
            "SecondWrapper": wrapper("Second notes", "SecondDetail"),
            "SecondDetail": {"type": "string", "description": hello(1000)},
        }
    },
}


@pytest.fixture(scope="module")
def groups_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the kennel groups document."""
    return OpenApiAdapter().build(copy.deepcopy(DOCUMENT), NAME, SHA)


SIX_BIG = [BIG[number] for number in range(1, 7)]


@pytest.mark.parametrize(
    ("budget", "stubs"),
    [
        pytest.param(4_000, [False, False, True, True, True, True], id="4k-two-rendered"),
        pytest.param(8_000, [False, False, False, False, False, True], id="8k-five-rendered"),
        pytest.param(16_000, [False, False, False, False, False, False], id="16k-all-six-rendered"),
    ],
)
def test_rank_greedy_renders_results_in_rank_order_until_the_list_budget_is_spent(budget, stubs, groups_graph):
    entries = build_list(groups_graph, SIX_BIG, budget, "rank-greedy")
    assert [entry.render is None for entry in entries] == stubs


def test_rank_greedy_stubs_every_result_after_the_first_that_does_not_fit(groups_graph):
    # big3 does not fit what 4,000 leaves after big1 and big2; small01 would, but comes after it.
    entries = build_list(groups_graph, [BIG[1], BIG[2], BIG[3], SMALL[1]], 4_000, "rank-greedy")
    assert [entry.render is None for entry in entries] == [False, False, True, True]


def test_rank_greedy_stub_holds_the_method_path_and_summary_on_one_line(groups_graph):
    entries = build_list(groups_graph, [BIG[1], BIG[2], BIG[3]], 4_000, "rank-greedy")
    text = entries[2].text
    assert ("get" in text.lower(), "/big3" in text, "Big group three" in text, "\n" in text, "hello" in text) == (
        True,
        True,
        True,
        False,
        False,
    )


def test_stub_line_holds_the_method_path_and_summary_on_one_line(groups_graph):
    line = format_stub(groups_graph, SMALL[7])
    assert ("get" in line.lower(), "/small07" in line, "Small group 07" in line, "\n" in line) == (
        True,
        True,
        True,
        False,
    )


SCRAMBLED = [SMALL[number] for number in (7, 3, 12, 1, 10, 5, 9, 2, 11, 4, 8, 6)]
TOP_10 = [SMALL[number] for number in (7, 3, 12, 1, 10, 5, 9, 2, 11, 4)]


@pytest.mark.parametrize("rule", ["rank-greedy", "equal-split"])
def test_list_holds_the_top_10_of_a_longer_ranking_in_rank_order(rule, groups_graph):
    entries = build_list(groups_graph, SCRAMBLED, 16_000, rule)
    assert [entry.operation for entry in entries] == TOP_10


@pytest.mark.parametrize("rule", ["rank-greedy", "equal-split"])
def test_list_of_an_empty_ranking_is_empty(rule, groups_graph):
    assert build_list(groups_graph, [], 16_000, rule) == []


LEAD_THEN_NINE = [LEAD, *(SMALL[number] for number in range(1, 10))]


@pytest.mark.parametrize(
    ("rule", "cut", "whole"),
    [
        pytest.param("rank-greedy", False, True, id="rank-greedy-renders-up-to-4k"),
        pytest.param("equal-split", True, False, id="equal-split-renders-up-to-a-1600-share"),
    ],
)
def test_top_result_gets_its_whole_render_under_rank_greedy_and_only_its_share_under_equal_split(
    rule, cut, whole, groups_graph
):
    # The nine small results leave most of 16,000 unused; equal split still holds the lead to its share.
    entries = build_list(groups_graph, LEAD_THEN_NINE, 16_000, rule)
    text = entries[0].text
    assert ("$omitted" in text, hello(3000) in text, "Lead notes" in text) == (cut, whole, True)


SECOND_THEN_NINE = [SECOND, *(SMALL[number] for number in range(1, 10))]


@pytest.mark.parametrize(
    ("budget", "cut", "whole"),
    [
        pytest.param(8_000, True, False, id="8k-share-800-cuts-second"),
        pytest.param(16_000, False, True, id="16k-share-1600-holds-second-whole"),
    ],
)
def test_equal_split_share_is_the_list_budget_divided_among_10_results(budget, cut, whole, groups_graph):
    entries = build_list(groups_graph, SECOND_THEN_NINE, budget, "equal-split")
    text = entries[0].text
    assert ("$omitted" in text, hello(1000) in text) == (cut, whole)


@pytest.mark.parametrize(
    ("share", "cut", "whole"),
    [
        pytest.param(800, True, False, id="share-800-cuts"),
        pytest.param(1_600, False, True, id="share-1600-whole"),
    ],
)
def test_render_share_cuts_a_reference_beyond_the_share(share, cut, whole, groups_graph):
    text = render_share(groups_graph, SECOND, share).text
    assert ("$omitted" in text, hello(1000) in text) == (cut, whole)
