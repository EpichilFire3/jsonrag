"""List cost over a render over the line (.spec/p2-assembly-card.md, Addendum 9 Behaviour 79 and 84a, on requirement
10's list cost; ticket #82 criterion 3).

Token statistics, list cost's included, take renders over the line wherever a count exists: a render over the line
keeps its o200k_base count, so a list holding one is summed as it is. A serialisation requirement 80's bound left
unwritten has no count and is counted apart, so a list holding one has no total, is not counted as over the cap, and
stays out of the mean and p95 (84a: "has no count").

ListCost is given a fresh embedding cache directory under the test's temporary root, so the vectors it lacks are
computed locally with bge-small; it needs the model in the local Hugging Face cache (as
tests/p2_assembly/test_list_cost_table.py does). The cells are the five fixed 2b cells and the three candidates, every
cell a run without a plan renders under.

The hand document is built through the real OpenAPI adapter. Its one operation, getHuge (GET /huge), references
Huge, a description of 221,264 words of "hello", one o200k_base token each
(tests/p2_assembly/test_budgeted_pass_bound.py relies on the same). Under inline-stub its minified and pretty renders
count at least 221,264 and are over the line; minified is over 131,072 / 0.75, so its yaml, ts-like, flat-paths and
unquoted renders are left unwritten. Every list of the one query holds getHuge alone, at every k.
"""

import copy
from types import SimpleNamespace

import pytest

from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.queries import GoldOp, Query
from p2_assembly.list_cost import ListCost
from p2_assembly.plan_2b import Cell

WORKLOAD = "w-guru"
NAME = "huge.json"
SHA = "4f5e6d7c8b9a0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796"
CELLS = [
    Cell("inline-stub", "minified"),
    Cell("pointers", "minified"),
    Cell("budgeted-1k", "minified"),
    Cell("inline-stub", "pretty"),
    Cell("inline-stub", "unquoted"),
    Cell("inline-stub", "ts-like"),
    Cell("inline-stub", "yaml"),
    Cell("inline-stub", "flat-paths"),
]
COUNTED = ["minified", "pretty"]
UNWRITTEN = ["flat-paths", "ts-like", "unquoted", "yaml"]

HUGE = {
    "openapi": "3.0.3",
    "info": {"title": "Huge notes", "version": "1.0.0"},
    "paths": {
        "/huge": {
            "get": {
                "operationId": "getHuge",
                "responses": {
                    "200": {
                        "description": "ok",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Huge"}}},
                    }
                },
            }
        }
    },
    "components": {"schemas": {"Huge": {"type": "string", "description": " ".join(["hello"] * 221_264)}}},
}

QUERY = Query(
    id="guru-9101",
    workload=WORKLOAD,
    doc=NAME,
    style="llm",
    text="which call reads the huge notes",
    gold=(GoldOp(method="GET", path="/huge", files=(NAME,), equivalents=()),),
    gold_pointer=None,
    author="annotator-1",
    scope=(NAME,),
    quartile=1,
)


@pytest.fixture(scope="module")
def huge_cost(tmp_path_factory):
    """ListCost over the huge document's one query, the document prepared, measured and released."""
    cost = ListCost(CELLS, cache=tmp_path_factory.mktemp("embeddings"))
    lists = SimpleNamespace(
        name=NAME, graph=OpenApiAdapter().build(copy.deepcopy(HUGE), NAME, SHA), queries=[QUERY]
    )
    progress = []
    cost.prepare(lists)
    cost.measure(WORKLOAD, lists, QUERY, progress.append)
    cost.release(lists)
    return cost


@pytest.fixture(scope="module")
def inline_stub_records(huge_cost, read_table):
    """The list cost table's inline-stub records, by serialisation, then (configuration, k)."""
    _, records = read_table(huge_cost.table())
    return {
        serialisation: {
            (record["configuration"], record["k"]): record
            for record in records
            if record["policy"] == "inline-stub" and record["serialisation"] == serialisation
        }
        for serialisation in [*COUNTED, *UNWRITTEN]
    }


def inline_stub_lists(cost, serialisation):
    """Every list of the inline-stub cell of one serialisation, under both configurations and every k."""
    return [
        entry
        for (_, _, cell, _), entries in cost.lists.items()
        if cell == Cell("inline-stub", serialisation)
        for entry in entries
    ]


@pytest.mark.parametrize("serialisation", COUNTED)
def test_list_of_a_render_over_the_line_with_a_count_is_summed_as_it_is(serialisation, huge_cost):
    entries = inline_stub_lists(huge_cost, serialisation)
    assert {(entry.tokens >= 221_264, entry.is_unwritten) for entry in entries} == {(True, False)}


@pytest.mark.parametrize("serialisation", UNWRITTEN)
def test_list_holding_a_render_left_unwritten_has_no_count_and_is_marked_unwritten(serialisation, huge_cost):
    entries = inline_stub_lists(huge_cost, serialisation)
    assert {(entry.tokens, entry.is_unwritten) for entry in entries} == {(None, True)}


@pytest.mark.parametrize("serialisation", COUNTED)
def test_list_cost_table_mean_includes_a_list_of_a_render_over_the_line(serialisation, inline_stub_records):
    records = inline_stub_records[serialisation]
    assert {(float(record["mean"]) >= 221_264, float(record["unwritten_lists"])) for record in records.values()} == {
        (True, 0.0)
    }


@pytest.mark.parametrize("serialisation", UNWRITTEN)
def test_list_cost_table_counts_a_list_left_unwritten_apart(serialisation, inline_stub_records):
    records = inline_stub_records[serialisation]
    assert {
        (float(record["over_cap_lists"]), float(record["unwritten_lists"]), record["mean"], record["p95"])
        for record in records.values()
    } == {(0.0, 1.0, "", "")}
