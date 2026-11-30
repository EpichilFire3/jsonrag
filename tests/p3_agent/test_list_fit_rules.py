"""How a result enters a list (.epf3/spec/p3-agent-card.md, Addendum 1 Behaviour 61, narrowing requirement 4 inside
lists).

Under equal split, each result renders as budgeted to its share of the list budget (budget / 10); a result whose
unexpanded render already exceeds its share appears as a one-line stub. An operation over 4k before any expansion is
sent unexpanded and flagged when it fits what is left of the list budget under rank-greedy, and otherwise becomes a stub
like any other result that does not fit; under equal split it always exceeds its share and is a stub. An entry whose
render is None is a stub. The list budgets are 4,000, 8,000 and 16,000 o200k_base tokens (ledger ruling R2).

The hand document is built through the real OpenAPI adapter; each long text is words of "hello", one o200k_base token
each (tests/p2_assembly/test_budgeted_renders.py).

- big1 to big3 each hold 1,400 words in their own description and no reference: each renders at 1,400 tokens and a
  little more, over an 800 share (8,000 / 10) and under a 1,600 share (16,000 / 10); three fit 8,000 under rank-greedy.
- small01 to small09 each hold a few words.
- annualReport holds 4,500 words in its own description and references Report, small: over 4k before any expansion,
  over every share, under 8,000 alone and over what 8,000 leaves after big1 to big3.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p3_agent.lists import build_list

NAME = "kennel-fits.json"
SHA = "2b3c4d5e6f7a8b9c2b3c4d5e6f7a8b9c2b3c4d5e6f7a8b9c2b3c4d5e6f7a8b9c"
BIG_WORDS = ["one", "two", "three"]


def hello(words):
    """A text of the given number of words of "hello", one o200k_base token each."""
    return " ".join(["hello"] * words)


HELLO_4500 = hello(4500)


def operation_id(path, method="get"):
    """The id of the operation at path and method in the hand document (ledger ruling R1)."""
    return f"{NAME}#/paths/{path.replace('/', '~1')}/{method}"


DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Fits", "version": "1.0.0"},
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
            for number in range(1, 4)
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
            for number in range(1, 10)
        },
        "/reports": {
            "get": {
                "operationId": "annualReport",
                "summary": "Read the annual report",
                "description": HELLO_4500,
                "responses": {
                    "200": {
                        "description": "The report",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Report"}}},
                    }
                },
            }
        },
    },
    "components": {
        "schemas": {
            "Report": {
                "type": "object",
                "properties": {"total": {"type": "integer", "description": "Dogs placed this year"}},
            }
        }
    },
}

BIG = {number: operation_id(f"/big{number}") for number in range(1, 4)}
NINE_SMALL = [operation_id(f"/small{number:02d}") for number in range(1, 10)]
ANNUAL_REPORT = operation_id("/reports")


@pytest.fixture(scope="module")
def fits_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the kennel fits document."""
    return OpenApiAdapter().build(copy.deepcopy(DOCUMENT), NAME, SHA)


@pytest.mark.parametrize(
    ("budget", "stubbed"),
    [
        pytest.param(8_000, True, id="share-800-under-the-unexpanded-render"),
        pytest.param(16_000, False, id="share-1600-holds-the-unexpanded-render"),
    ],
)
def test_equal_split_stubs_a_result_whose_unexpanded_render_exceeds_its_share(budget, stubbed, fits_graph):
    entries = build_list(fits_graph, [BIG[1], *NINE_SMALL], budget, "equal-split")
    assert (entries[0].render is None) is stubbed


def test_equal_split_renders_every_result_after_a_stubbed_one(fits_graph):
    # big1 is a stub at an 800 share; each small result fits its own share whatever came before it.
    entries = build_list(fits_graph, [BIG[1], *NINE_SMALL], 8_000, "equal-split")
    assert [entry.render is None for entry in entries[1:]] == [False] * 9


def test_rank_greedy_sends_an_operation_over_4k_unexpanded_and_flagged_when_it_fits_what_is_left(fits_graph):
    # Unexpanded: its own 4,500 words whole, Report not inlined.
    entry = build_list(fits_graph, [ANNUAL_REPORT, NINE_SMALL[0]], 8_000, "rank-greedy")[0]
    assert (
        entry.render is None,
        entry.is_flagged,
        HELLO_4500 in entry.text,
        "Dogs placed this year" in entry.text,
    ) == (False, True, True, False)


@pytest.mark.parametrize(
    ("ranking", "budget"),
    [
        pytest.param([ANNUAL_REPORT], 4_000, id="over-a-4k-list-budget-on-its-own"),
        pytest.param([BIG[1], BIG[2], BIG[3], ANNUAL_REPORT], 8_000, id="over-what-8k-leaves-after-three-results"),
    ],
)
def test_rank_greedy_stubs_an_operation_over_4k_that_does_not_fit_what_is_left(ranking, budget, fits_graph):
    entries = build_list(fits_graph, ranking, budget, "rank-greedy")
    assert entries[-1].render is None


def test_equal_split_shows_an_operation_over_4k_as_a_stub(fits_graph):
    # 16,000 gives the largest share, 1,600, still under the 4,500 words.
    entries = build_list(fits_graph, [ANNUAL_REPORT, *NINE_SMALL], 16_000, "equal-split")
    assert entries[0].render is None
