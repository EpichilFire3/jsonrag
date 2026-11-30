"""The run's render cache (`p3_agent.lists.Renders`): a list built through it is the list built fresh, whatever was built
through it before, in every budget, rule and serialisation, and a cache shared by two specifications keeps their
renders apart.

The hand document's results cover every way a result enters a list: rendered whole, budgeted, flagged over 4k, and a
stub (the shapes of test_list_fit_rules.py's kennel fits document). Each long text is words of "hello", one o200k_base
token each.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p3_agent.lists import LIST_BUDGETS, RULES, Renders, build_list

NAME = "kennel-cache.json"
SHA = "3c4d5e6f7a8b9c0d3c4d5e6f7a8b9c0d3c4d5e6f7a8b9c0d3c4d5e6f7a8b9c0d"


def get(operation_id, description, schema=None):
    response = {"description": "ok"}
    if schema:
        response["content"] = {"application/json": {"schema": {"$ref": schema}}}
    return {
        "get": {
            "operationId": operation_id,
            "summary": operation_id,
            "description": description,
            "responses": {"200": response},
        }
    }


DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Cache", "version": "1.0.0"},
    "paths": {
        **{f"/big{n}": get(f"listBig{n}", " ".join(["hello"] * 1400)) for n in range(1, 4)},
        **{f"/small{n:02d}": get(f"listSmall{n:02d}", "Short notes") for n in range(1, 10)},
        "/reports": get("annualReport", " ".join(["hello"] * 4500), "#/components/schemas/Report"),
    },
    "components": {"schemas": {"Report": {"type": "object", "properties": {"total": {"type": "integer"}}}}},
}


def operation_id(path):
    return f"{NAME}#/paths/{path.replace('/', '~1')}/get"


BIG = {n: operation_id(f"/big{n}") for n in range(1, 4)}
NINE_SMALL = [operation_id(f"/small{n:02d}") for n in range(1, 10)]
ANNUAL_REPORT = operation_id("/reports")

BIG_FIRST = [BIG[1], *NINE_SMALL]
FLAGGED_FIRST = [ANNUAL_REPORT, *BIG.values(), *NINE_SMALL[:6]]
# One case for each budget, rule, serialisation and ranking, each budget under both rules across the cases.
CASES = [
    pytest.param(BIG_FIRST, 4_000, "rank-greedy", "unquoted", id="4k-rank-greedy-unquoted"),
    pytest.param(FLAGGED_FIRST, 4_000, "equal-split", "unquoted", id="4k-equal-split-flagged"),
    pytest.param(BIG_FIRST, 8_000, "equal-split", "minified", id="8k-equal-split-minified"),
    pytest.param(FLAGGED_FIRST, 8_000, "rank-greedy", "unquoted", id="8k-rank-greedy-flagged"),
    pytest.param(FLAGGED_FIRST, 16_000, "rank-greedy", "minified", id="16k-rank-greedy-minified"),
    pytest.param(BIG_FIRST, 16_000, "equal-split", "unquoted", id="16k-equal-split-unquoted"),
]


def build_graph(document=DOCUMENT, sha=SHA):
    return OpenApiAdapter().build(copy.deepcopy(document), NAME, sha)


@pytest.fixture(scope="module")
def warm_renders():
    """One cache that every budget, rule and serialisation has already been built through, on both rankings."""
    graph, renders = build_graph(), Renders()
    for ranking in (BIG_FIRST, FLAGGED_FIRST):
        for budget in LIST_BUDGETS:
            for rule in RULES:
                for serialisation in ("unquoted", "minified"):
                    build_list(graph, ranking, budget, rule, serialisation, renders)
    return graph, renders


@pytest.mark.parametrize(("ranking", "budget", "rule", "serialisation"), CASES)
def test_cached_list_is_the_fresh_list(ranking, budget, rule, serialisation, warm_renders):
    graph, renders = warm_renders
    cached = build_list(graph, ranking, budget, rule, serialisation, renders)
    assert cached == build_list(graph, ranking, budget, rule, serialisation)


def test_cached_list_keeps_the_render_text(warm_renders):
    graph, renders = warm_renders
    ranking = BIG_FIRST
    cached = build_list(graph, ranking, 8_000, "rank-greedy", renders=renders)
    assert [entry.text for entry in cached] == [
        entry.text for entry in build_list(graph, ranking, 8_000, "rank-greedy")
    ]


def test_shared_cache_keeps_two_specifications_apart():
    """Two graphs with the same operation ids and different text: each list through one cache is its own fresh list."""
    changed = copy.deepcopy(DOCUMENT)
    changed["paths"]["/big1"]["get"]["description"] = "Now a short description"
    first, second = build_graph(), build_graph(changed, "f" * 64)
    renders = Renders()
    ranking = BIG_FIRST
    lists = [build_list(graph, ranking, 4_000, "rank-greedy", renders=renders) for graph in (first, second)]
    assert lists == [build_list(graph, ranking, 4_000, "rank-greedy") for graph in (first, second)]
