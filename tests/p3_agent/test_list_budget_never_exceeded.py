"""A rank-greedy list never exceeds its list budget, stubs included (.epf3/spec/p3-agent-card.md, Behaviour 5 and
requirement 61; ticket #101 criterion 2; ledger ruling "stub budget").

Requirement 61's rank-greedy fit: "a result whose render does not fit what is left of the list budget, and every result
after it, appears as a one-line stub, so a list never exceeds its budget". A stub is a line of its own and counts against
the budget.

The hand document holds ten operations, each with a summary of 200 words of "hello" and a description of 1,400 words,
one o200k_base token each (tests/p2_assembly/test_budgeted_renders.py). Each renders at about 1,600 tokens and its
one-line stub holds the summary, about 200 tokens. Were the stubs free, a 4,000 list would hold two renders (3,200) and
eight stubs (1,600 more), over its budget; an 8,000 list would hold five renders (8,000 or a little more) and five stubs.
The list is measured as the o200k_base tokens of its entries' texts, summed.
"""

import copy

import pytest
import tiktoken

from jsonrag.openapi import OpenApiAdapter
from p3_agent.lists import build_list

O200K_BASE = tiktoken.get_encoding("o200k_base")
NAME = "kennel-items.json"
SHA = "6a7b8c9d0e1f2a3b6a7b8c9d0e1f2a3b6a7b8c9d0e1f2a3b6a7b8c9d0e1f2a3b"


def hello(words):
    """A text of the given number of words of "hello", one o200k_base token each."""
    return " ".join(["hello"] * words)


def operation_id(number):
    """The id of the GET operation at /item<number> in the hand document (ledger ruling R1)."""
    return f"{NAME}#/paths/~1item{number:02d}/get"


DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Items", "version": "1.0.0"},
    "paths": {
        f"/item{number:02d}": {
            "get": {
                "operationId": f"readItem{number:02d}",
                "summary": hello(200),
                "description": hello(1400),
                "responses": {"200": {"description": "ok"}},
            }
        }
        for number in range(1, 11)
    },
}
RANKING = [operation_id(number) for number in range(1, 11)]


@pytest.fixture(scope="module")
def items_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the kennel items document."""
    return OpenApiAdapter().build(copy.deepcopy(DOCUMENT), NAME, SHA)


@pytest.mark.parametrize("budget", [4_000, 8_000, 16_000])
def test_rank_greedy_list_never_exceeds_its_budget_with_its_stubs_counted(budget, items_graph):
    entries = build_list(items_graph, RANKING, budget, "rank-greedy")
    total = sum(len(O200K_BASE.encode_ordinary(entry.text)) for entry in entries)
    # The first result fits whatever the budget (1,600 plus nine stubs of 200 is under 4,000), so it is rendered.
    assert (total <= budget, entries[0].render is not None) == (True, True)
