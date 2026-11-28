"""Visibility measured per size class (.epf3/spec/p3-agent-card.md, Addendum 1 Behaviour 57 and 58).

Stage 3a still measures both visibility rates at list budgets 4k, 8k and 16k under both division rules, and the list
budget is chosen per size class of the task's specification (small: at most 100 operations; large: more), so the rates
are measured per size class, budget and rule over that class's P3 tasks.

Two hand documents, built through the real OpenAPI adapter; each long text is words of "hello", one o200k_base token each
(tests/p2_assembly/test_budgeted_renders.py).

- kennel-small.json, three operations (small): alpha, beta and gamma each hold 1,400 words in their own description.
  Under rank-greedy, two fit 4,000 and the third does not; all three fit 8,000.
- kennel-large.json, 101 tiny operations (large).

The size class follows the specification, not the workload: the task on the small specification is a W-BIG task, the one
on the large specification a W-GURU task. Its gold operation ranked third, the W-BIG task's gold operation and its gold
field (gamma's description) are stubbed at 4k under rank-greedy; the W-GURU task's tiny gold operation, ranked first, is
rendered everywhere. Pooled, the two would read 0.5.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.queries import GoldOp, Query
from p3_agent.stage_3a import measure_visibility

SMALL_NAME = "kennel-small.json"
LARGE_NAME = "kennel-large.json"
SHAS = {
    SMALL_NAME: "4d5e6f7a8b9c0d1e4d5e6f7a8b9c0d1e4d5e6f7a8b9c0d1e4d5e6f7a8b9c0d1e",
    LARGE_NAME: "6f7a8b9c0d1e2f3a6f7a8b9c0d1e2f3a6f7a8b9c0d1e2f3a6f7a8b9c0d1e2f3a",
}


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


DOCUMENTS = {
    SMALL_NAME: {
        "openapi": "3.0.3",
        "info": {"title": "Kennel Small", "version": "1.0.0"},
        "paths": {
            "/alpha": {"get": listed("listAlpha", "List alpha", hello(1400))},
            "/beta": {"get": listed("listBeta", "List beta", hello(1400))},
            "/gamma": {"get": listed("listGamma", "List gamma", hello(1400))},
        },
    },
    LARGE_NAME: {
        "openapi": "3.0.3",
        "info": {"title": "Kennel Large", "version": "1.0.0"},
        "paths": {
            f"/entry{number:03d}": {
                "get": listed(f"getEntry{number:03d}", f"Entry {number:03d}", f"Entry {number:03d} details")
            }
            for number in range(1, 102)
        },
    },
}

ALPHA = f"{SMALL_NAME}#/paths/~1alpha/get"
BETA = f"{SMALL_NAME}#/paths/~1beta/get"
GAMMA = f"{SMALL_NAME}#/paths/~1gamma/get"
ENTRY_001 = f"{LARGE_NAME}#/paths/~1entry001/get"


def query(query_id, workload, document, path, gold_pointer):
    """A query on document whose one gold operation is GET path, with the gold pointer given."""
    return Query(
        id=query_id,
        workload=workload,
        doc=document,
        style="llm",
        text=f"which call answers {query_id}",
        gold=(GoldOp(method="GET", path=path, files=(document,), equivalents=()),),
        gold_pointer=gold_pointer,
        author="annotator-1",
        scope=(document,),
        quartile=1 if workload == "w-guru" else None,
    )


TASKS = [
    query("big-0001", "w-big", SMALL_NAME, "/gamma", "/paths/~1gamma/get/description"),
    query("guru-0001", "w-guru", LARGE_NAME, "/entry001", "/paths/~1entry001/get/description"),
]
RANKINGS = {"big-0001": [ALPHA, BETA, GAMMA], "guru-0001": [ENTRY_001]}


@pytest.fixture(scope="module")
def visibility():
    """The visibility records of the two tasks, by (size class, budget, rule)."""
    graphs = {
        name: OpenApiAdapter().build(copy.deepcopy(document), name, SHAS[name]) for name, document in DOCUMENTS.items()
    }
    records = measure_visibility(TASKS, graphs.__getitem__, lambda task: RANKINGS[task.id])
    return {(record.size_class, record.budget, record.rule): record for record in records}


@pytest.mark.parametrize(
    ("key", "operations", "fields"),
    [
        pytest.param(("small", 4_000, "rank-greedy"), 0.0, 0.0, id="small-4k-rank-greedy-gamma-stubbed"),
        pytest.param(("small", 8_000, "rank-greedy"), 1.0, 1.0, id="small-8k-rank-greedy-gamma-rendered"),
        pytest.param(("large", 4_000, "rank-greedy"), 1.0, 1.0, id="large-4k-rank-greedy-not-pooled-with-small"),
    ],
)
def test_visibility_rates_per_size_class_budget_and_rule(key, operations, fields, visibility):
    record = visibility[key]
    assert (record.operations, record.fields) == pytest.approx((operations, fields))


def test_visibility_covers_4k_8k_and_16k_under_both_rules_for_both_size_classes(visibility):
    assert sorted(visibility) == [
        ("large", 4_000, "equal-split"),
        ("large", 4_000, "rank-greedy"),
        ("large", 8_000, "equal-split"),
        ("large", 8_000, "rank-greedy"),
        ("large", 16_000, "equal-split"),
        ("large", 16_000, "rank-greedy"),
        ("small", 4_000, "equal-split"),
        ("small", 4_000, "rank-greedy"),
        ("small", 8_000, "equal-split"),
        ("small", 8_000, "rank-greedy"),
        ("small", 16_000, "equal-split"),
        ("small", 16_000, "rank-greedy"),
    ]
