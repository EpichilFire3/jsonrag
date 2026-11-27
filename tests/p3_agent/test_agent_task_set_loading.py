"""The queries of one drawn agent task set (.epf3/spec/p3-agent-card.md, requirements 15 and 16; ticket #100 criterion 6).

load_set gives the queries of a named set in the set's order, each with its style, its gold operations and their
equivalents, which the plan grader reads. The sets here are written by hand in the frozen file's shape over the hand
task corpus (tests/p3_agent/conftest.py): each set mixes the two workloads, W-BIG first in screen and W-GURU first in
converge, so a load that regroups or sorts by workload or id shows. guru-hand-body's gold operation has PUT /orders as
its equivalent.
"""

from p3_agent.task_sets import load_set

HAND_SETS = {
    "seed": 20261127,
    "eligible": {"w-guru": 175, "w-big": 175},
    "sets": {
        "screen": [
            {"id": "big-hand-three-op", "workload": "w-big", "style": "human", "operations": 3},
            {"id": "guru-hand-body", "workload": "w-guru", "style": "llm", "operations": 1},
        ],
        "converge": [
            {"id": "guru-hand-ref-query", "workload": "w-guru", "style": "human", "operations": 1},
            {"id": "big-hand-two-op", "workload": "w-big", "style": "llm", "operations": 2},
        ],
    },
}


def test_load_set_gives_the_set_queries_in_the_set_order(task_corpus):
    queries = load_set(HAND_SETS, "screen", task_corpus.root)
    assert [query.id for query in queries] == ["big-hand-three-op", "guru-hand-body"]


def test_load_set_gives_each_query_its_gold_operations_and_equivalents(task_corpus):
    queries = load_set(HAND_SETS, "screen", task_corpus.root)
    assert [
        (query.id, [(gold.method.upper(), gold.path, gold.equivalents) for gold in query.gold]) for query in queries
    ] == [
        (
            "big-hand-three-op",
            [("POST", "/carts", ()), ("POST", "/carts/{id}/items", ()), ("POST", "/checkout", ())],
        ),
        ("guru-hand-body", [("POST", "/orders", (("PUT", "/orders"),))]),
    ]


def test_load_set_gives_each_query_its_style(task_corpus):
    queries = load_set(HAND_SETS, "converge", task_corpus.root)
    assert [(query.id, query.style) for query in queries] == [
        ("guru-hand-ref-query", "human"),
        ("big-hand-two-op", "llm"),
    ]
