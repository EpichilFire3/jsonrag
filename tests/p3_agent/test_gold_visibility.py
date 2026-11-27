"""Gold-operation and gold-field visibility in lists (.epf3/spec/p3-agent-card.md, Behaviour 12; ticket #101
criterion 5).

Stage 3a measures, per workload, list budget {4k, 8k, 16k} x division rule {rank-greedy, equal split}, two rates over
the P3 tasks: the share of gold operations rendered in full within the list, and the share of gold fields visible
within it, with lists of k = 10 results. A stub is not a render. A gold field is a query's gold pointer, a pointer into
the document; it is visible when the render of one of the query's gold operations holds it, and a field cut to an
$omitted marker is not visible ("a list that shows operations but cuts their fields would break request construction").

The hand document is built through the real OpenAPI adapter; each long text is words of "hello", one o200k_base token
each (tests/p2_assembly/test_budgeted_renders.py).

- alpha, beta and gamma each hold 1,400 words in their own description: under rank-greedy, two fit 4,000 and the third
  does not; all three fit 8,000; each fits a 1,600 share (16,000 / 10).
- delta is small.
- epsilon's request body references Epsilon, small (its notes property is the gold field of one query), which
  references Record, 5,000 words: its default render cuts Record to an $omitted marker (Behaviour 4).
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.queries import GoldOp, Query
from p3_agent.lists import build_list
from p3_agent.stage_3a import measure_visibility, visible_gold

NAME = "kennel-gold.json"
SHA = "7c8d9e0f1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d"


def hello(words):
    """A text of the given number of words of "hello", one o200k_base token each."""
    return " ".join(["hello"] * words)


def listed(operation_id, summary, description):
    """A GET operation with the summary and description given."""
    return {
        "operationId": operation_id,
        "summary": summary,
        "description": description,
        "responses": {"200": {"description": "ok"}},
    }


DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Gold", "version": "1.0.0"},
    "paths": {
        "/alpha": {"get": listed("listAlpha", "List alpha", hello(1400))},
        "/beta": {"get": listed("listBeta", "List beta", hello(1400))},
        "/gamma": {"get": listed("listGamma", "List gamma", hello(1400))},
        "/delta": {"get": listed("getDelta", "Fetch delta", "Delta details")},
        "/epsilon": {
            "post": {
                "operationId": "fileEpsilon",
                "summary": "File epsilon",
                "requestBody": {
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Epsilon"}}}
                },
                "responses": {"201": {"description": "Filed"}},
            }
        },
    },
    "components": {
        "schemas": {
            "Epsilon": {
                "type": "object",
                "properties": {
                    "notes": {"type": "string", "description": "Epsilon notes"},
                    "record": {"$ref": "#/components/schemas/Record"},
                },
            },
            "Record": {"type": "string", "description": hello(5000)},
        }
    },
}

ALPHA = f"{NAME}#/paths/~1alpha/get"
BETA = f"{NAME}#/paths/~1beta/get"
GAMMA = f"{NAME}#/paths/~1gamma/get"
DELTA = f"{NAME}#/paths/~1delta/get"
EPSILON = f"{NAME}#/paths/~1epsilon/post"

GAMMA_DESCRIPTION = "/paths/~1gamma/get/description"
DELTA_DESCRIPTION = "/paths/~1delta/get/description"
EPSILON_NOTES = "/components/schemas/Epsilon/properties/notes"
RECORD_DESCRIPTION = "/components/schemas/Record/description"


def gold(method, path):
    return GoldOp(method=method, path=path, files=(NAME,), equivalents=())


def query(query_id, workload, golds, gold_pointer):
    """A query on the hand document with the gold operations and gold pointer given."""
    return Query(
        id=query_id,
        workload=workload,
        doc=NAME,
        style="llm",
        text=f"which call answers {query_id}",
        gold=tuple(golds),
        gold_pointer=gold_pointer,
        author="annotator-1",
        scope=(NAME,),
        quartile=1 if workload == "w-guru" else None,
    )


@pytest.fixture(scope="module")
def gold_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the hand document."""
    return OpenApiAdapter().build(copy.deepcopy(DOCUMENT), NAME, SHA)


@pytest.mark.parametrize(
    ("golds", "gold_pointer", "ranking", "budget", "expected"),
    [
        pytest.param([gold("GET", "/delta")], None, [DELTA], 16_000, (1, None), id="rendered-no-gold-field"),
        pytest.param(
            [gold("GET", "/gamma")],
            GAMMA_DESCRIPTION,
            [ALPHA, BETA, GAMMA],
            4_000,
            (0, False),
            id="stubbed-gold-operation-and-its-field-not-visible",
        ),
        pytest.param(
            [gold("GET", "/gamma")],
            GAMMA_DESCRIPTION,
            [ALPHA, BETA, GAMMA],
            8_000,
            (1, True),
            id="rendered-gold-operation-and-its-field-visible",
        ),
        pytest.param(
            [gold("GET", "/alpha"), gold("GET", "/gamma")],
            None,
            [ALPHA, BETA, GAMMA],
            4_000,
            (1, None),
            id="one-of-two-gold-operations-rendered",
        ),
        pytest.param(
            [gold("GET", "/delta")],
            DELTA_DESCRIPTION,
            [ALPHA],
            16_000,
            (0, False),
            id="gold-operation-outside-the-list",
        ),
    ],
)
def test_visible_gold_counts_gold_operations_rendered_in_the_list(
    golds, gold_pointer, ranking, budget, expected, gold_graph
):
    entries = build_list(gold_graph, ranking, budget, "rank-greedy")
    assert visible_gold(gold_graph, query("guru-0001", "w-guru", golds, gold_pointer), entries) == expected


@pytest.mark.parametrize(
    ("gold_pointer", "visible"),
    [
        pytest.param(EPSILON_NOTES, True, id="field-in-an-inlined-component-visible"),
        pytest.param(RECORD_DESCRIPTION, False, id="field-cut-to-an-omitted-marker-not-visible"),
    ],
)
def test_gold_field_is_visible_only_where_the_render_holds_it(gold_pointer, visible, gold_graph):
    entries = build_list(gold_graph, [EPSILON], 16_000, "rank-greedy")
    task = query("guru-0002", "w-guru", [gold("POST", "/epsilon")], gold_pointer)
    _, field = visible_gold(gold_graph, task, entries)
    assert field is visible


# Two W-GURU tasks: gamma ranked third with its description as gold field, and delta ranked first with no gold field.
# One W-BIG task: delta ranked first with its description as gold field.
TASKS = [
    query("guru-0001", "w-guru", [gold("GET", "/gamma")], GAMMA_DESCRIPTION),
    query("guru-0002", "w-guru", [gold("GET", "/delta")], None),
    query("big-0001", "w-big", [gold("GET", "/delta")], DELTA_DESCRIPTION),
]
RANKINGS = {"guru-0001": [ALPHA, BETA, GAMMA], "guru-0002": [DELTA], "big-0001": [DELTA]}


@pytest.fixture(scope="module")
def visibility(gold_graph):
    """The visibility records of the three tasks under the default budgets, by (workload, budget, rule)."""
    records = measure_visibility(TASKS, lambda _document: gold_graph, lambda task: RANKINGS[task.id])
    return {(record.workload, record.budget, record.rule): record for record in records}


@pytest.mark.parametrize(
    ("key", "operations", "fields"),
    [
        pytest.param(("w-guru", 4_000, "rank-greedy"), 0.5, 0.0, id="w-guru-4k-rank-greedy-gamma-stubbed"),
        pytest.param(("w-guru", 8_000, "rank-greedy"), 1.0, 1.0, id="w-guru-8k-rank-greedy-gamma-rendered"),
        pytest.param(("w-guru", 16_000, "equal-split"), 1.0, 1.0, id="w-guru-16k-equal-split-gamma-in-its-share"),
        pytest.param(("w-big", 4_000, "rank-greedy"), 1.0, 1.0, id="w-big-4k-rank-greedy-not-pooled-with-w-guru"),
    ],
)
def test_visibility_rates_per_workload_budget_and_rule(key, operations, fields, visibility):
    record = visibility[key]
    assert (record.operations, record.fields) == pytest.approx((operations, fields))


def test_visibility_covers_every_list_budget_and_rule_per_workload(visibility):
    assert sorted(visibility) == [
        ("w-big", 4_000, "equal-split"),
        ("w-big", 4_000, "rank-greedy"),
        ("w-big", 8_000, "equal-split"),
        ("w-big", 8_000, "rank-greedy"),
        ("w-big", 16_000, "equal-split"),
        ("w-big", 16_000, "rank-greedy"),
        ("w-guru", 4_000, "equal-split"),
        ("w-guru", 4_000, "rank-greedy"),
        ("w-guru", 8_000, "equal-split"),
        ("w-guru", 8_000, "rank-greedy"),
        ("w-guru", 16_000, "equal-split"),
        ("w-guru", 16_000, "rank-greedy"),
    ]


def test_visibility_counts_tasks_and_field_tasks(visibility):
    record = visibility[("w-guru", 4_000, "rank-greedy")]
    assert (record.tasks, record.field_tasks) == (2, 1)
