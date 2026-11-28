"""Stage 3a's report per size class (.epf3/spec/p3-agent-card.md, Addendum 1 Behaviour 57 and 58, Failure 66).

Stage 3a reports both visibility rates at 4k, 8k and 16k under both division rules for the record, per size class
(small: at most 100 operations; large: more), and chooses one pair per class. A size class with no P3 task falls back
to 8k with rank-greedy, recorded as a fallback in the verdict. The report is the Stage3a written to stage_3a.json, and a
fallback says so as its choice's is_fallback (ledger ruling R16); visibility.tsv holds one row per visibility record
(ledger ruling R7), each naming its size class in a cell of its own (ledger ruling R15).

The index is hand documents built through the real OpenAPI adapter, as in test_stage_3a_run.py: one W-SOC document of two
small operations, a small W-GURU document of two, and a W-BIG document that is either large (101 tiny operations) or
small (two). Each P3 task names one GET of its own document. Two runs:

- both classes: the W-BIG task's document is large, so each class has one task.
- small only: the W-BIG task's document is small, so the large class has no task.

Beside the size-class rows, the report keeps the same two rates per (workload, budget, rule) for the record
(requirement 12, Behaviour 57; ledger Round 4, ruling SPEC 3): Stage3a.workload_visibility in stage_3a.json, and rows in
visibility.tsv that name their workload as its literal value (w-guru, w-big) in a cell of their own (ledger ruling R24).
Only the size-class rows decide: in the small-only run W-BIG has rows of its own, and the large class still falls back.
Each workload holds one task, which has a gold field, so a workload row counts 1 task and 1 field task; the small-only
run's small class pools the two.

The embedder is the shared deterministic hash embedder (tests/conftest.py), the external boundary Retrieval declares,
and the cache a file cache in a temporary directory; every query is prepared before the stage and both run under the
shared connection guard (ledger ruling R9).
"""

import copy
from collections import Counter
from types import SimpleNamespace

import pytest
import tiktoken

from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.queries import GoldOp, Query
from p3_agent.stage_3a import CORE, HYBRID, Retrieval, Stage3a, run_stage_3a

# Loaded before the connection guard stands, the way every real run has it loaded before stage 3a.
O200K_BASE = tiktoken.get_encoding("o200k_base")

SOC = "soc-alerts.json"
GURU = "guru-kennels.json"
BIG_LARGE = "big-registry.json"
BIG_SMALL = "big-kennels.json"
SHAS = {
    SOC: "7a8b9c0d1e2f3a4b7a8b9c0d1e2f3a4b7a8b9c0d1e2f3a4b7a8b9c0d1e2f3a4b",
    GURU: "8b9c0d1e2f3a4b5c8b9c0d1e2f3a4b5c8b9c0d1e2f3a4b5c8b9c0d1e2f3a4b5c",
    BIG_LARGE: "9c0d1e2f3a4b5c6d9c0d1e2f3a4b5c6d9c0d1e2f3a4b5c6d9c0d1e2f3a4b5c6d",
    BIG_SMALL: "0d1e2f3a4b5c6d7e0d1e2f3a4b5c6d7e0d1e2f3a4b5c6d7e0d1e2f3a4b5c6d7e",
}


def two_operations(title, path, listing, adding):
    """A document of two small operations on path: GET (listing) and POST (adding)."""
    return {
        "openapi": "3.0.3",
        "info": {"title": title, "version": "1.0.0"},
        "paths": {
            path: {
                "get": {
                    "operationId": f"list{listing}",
                    "summary": f"List the {listing.lower()}",
                    "description": f"Every {listing.lower()} on record",
                    "responses": {"200": {"description": "ok"}},
                },
                "post": {
                    "operationId": f"add{adding}",
                    "summary": f"Add one {adding.lower()}",
                    "description": f"Records a new {adding.lower()}",
                    "responses": {"201": {"description": "created"}},
                },
            }
        },
    }


def registry(entries):
    """A document of the given number of tiny GET operations, /entry001 onwards."""
    return {
        "openapi": "3.0.3",
        "info": {"title": "Big Kennel Registry", "version": "1.0.0"},
        "paths": {
            f"/entry{number:03d}": {
                "get": {
                    "operationId": f"getEntry{number:03d}",
                    "summary": f"Read entry {number:03d}",
                    "description": f"Entry {number:03d} on record",
                    "responses": {"200": {"description": "ok"}},
                }
            }
            for number in range(1, entries + 1)
        },
    }


DOCUMENTS = {
    SOC: two_operations("Alert Desk", "/alerts", "Alerts", "Alert"),
    GURU: two_operations("Kennel Desk", "/kennels", "Kennels", "Kennel"),
    BIG_LARGE: registry(101),
    BIG_SMALL: two_operations("Big Kennel Desk", "/kennels", "Kennels", "Kennel"),
}


def query(query_id, workload, style, document, path, gold_pointer):
    """A query on document whose one gold operation is GET path."""
    return Query(
        id=query_id,
        workload=workload,
        doc=document,
        style=style,
        text=f"which call lists everything under {path}",
        gold=(GoldOp(method="GET", path=path, files=(document,), equivalents=()),),
        gold_pointer=gold_pointer,
        author="annotator-1",
        scope=(document,),
        quartile=1 if workload == "w-guru" else None,
    )


GURU_TASK = query("guru-0001", "w-guru", "llm", GURU, "/kennels", "/paths/~1kennels/get/description")
SOC_QUERIES = [query("soc-0001", "w-soc", "benchmark", SOC, "/alerts", None)]


def run(tmp_path_factory, make_hash_embedder, refuse_connections, tasks):
    """Stage 3a over the hand index for the tasks given, its vectors filled first, under the connection guard: the
    directory it wrote to."""
    graphs = {
        name: OpenApiAdapter().build(copy.deepcopy(document), name, SHAS[name]) for name, document in DOCUMENTS.items()
    }
    out = tmp_path_factory.mktemp("stage-3a-size-class")
    cache = FileEmbeddingCache(tmp_path_factory.mktemp("embedding-cache"))
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        core = Retrieval(CORE, make_hash_embedder(), cache, graphs.__getitem__)
        hybrid = Retrieval(HYBRID, make_hash_embedder(), cache, graphs.__getitem__)
        core.prepare([*tasks, *SOC_QUERIES])
        hybrid.prepare([*tasks, *SOC_QUERIES])
        run_stage_3a(tasks, SOC_QUERIES, graphs.__getitem__, core, hybrid, out)
    written = Stage3a.model_validate_json((out / "stage_3a.json").read_text(encoding="utf-8"))
    return SimpleNamespace(written=written, out=out)


@pytest.fixture(scope="module")
def both_classes(tmp_path_factory, make_hash_embedder, refuse_connections):
    """Stage 3a with one task on a small specification and one on a large one."""
    big_task = query("big-0001", "w-big", "llm", BIG_LARGE, "/entry001", "/paths/~1entry001/get/description")
    return run(tmp_path_factory, make_hash_embedder, refuse_connections, [GURU_TASK, big_task])


@pytest.fixture(scope="module")
def small_only(tmp_path_factory, make_hash_embedder, refuse_connections):
    """Stage 3a with both tasks on small specifications, so the large class has no task."""
    big_task = query("big-0001", "w-big", "llm", BIG_SMALL, "/kennels", "/paths/~1kennels/get/description")
    return run(tmp_path_factory, make_hash_embedder, refuse_connections, [GURU_TASK, big_task])


def test_stage_3a_report_shows_visibility_at_4k_8k_and_16k_for_both_rules_and_both_size_classes(both_classes):
    assert sorted((record.size_class, record.budget, record.rule) for record in both_classes.written.visibility) == [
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


def test_stage_3a_visibility_table_holds_six_rows_per_size_class(both_classes):
    # Three list budgets x two division rules per size class, under one header row.
    rows = (both_classes.out / "visibility.tsv").read_text(encoding="utf-8").removesuffix("\n").split("\n")[1:]
    classes = Counter(cell for row in rows for cell in row.split("\t") if cell in ("small", "large"))
    assert dict(classes) == {"small": 6, "large": 6}


def test_stage_3a_report_records_a_measured_choice_for_each_size_class(both_classes):
    assert {choice.size_class: choice.is_fallback for choice in both_classes.written.choices} == {
        "small": False,
        "large": False,
    }


@pytest.fixture(scope="module")
def small_only_choices(small_only):
    """The written choices of the small-only run, as (budget, rule, is_fallback) by size class."""
    return {
        choice.size_class: (choice.budget, choice.rule, choice.is_fallback) for choice in small_only.written.choices
    }


def test_stage_3a_report_records_the_8k_rank_greedy_fallback_for_a_size_class_with_no_task(small_only_choices):
    assert small_only_choices["large"] == (8_000, "rank-greedy", True)


WORKLOAD_KEYS = [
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

# (tasks, field tasks) of every workload row: one task each, with a gold field.
ONE_TASK_EACH = dict.fromkeys(WORKLOAD_KEYS, (1, 1))


def test_stage_3a_report_records_visibility_per_workload_at_4k_8k_and_16k_for_both_rules(both_classes):
    records = both_classes.written.workload_visibility
    assert sorted((record.workload, record.budget, record.rule) for record in records) == WORKLOAD_KEYS


def count_named_cells(table, names):
    """How many cells below the header row of the tab-separated table are each of the names."""
    rows = table.read_text(encoding="utf-8").removesuffix("\n").split("\n")[1:]
    return dict(Counter(cell for row in rows for cell in row.split("\t") if cell in names))


def test_stage_3a_visibility_table_holds_six_rows_per_workload_beside_the_size_class_rows(both_classes):
    # Three list budgets x two division rules per workload and per size class, under the header row.
    groups = count_named_cells(both_classes.out / "visibility.tsv", ("small", "large", "w-guru", "w-big"))
    assert groups == {"small": 6, "large": 6, "w-guru": 6, "w-big": 6}


def test_stage_3a_workload_rows_count_each_workloads_own_tasks_not_the_size_class_pool(small_only):
    # Both tasks are on small specifications: the small class pools 2, each workload row counts its own 1.
    counts = {
        (record.workload, record.budget, record.rule): (record.tasks, record.field_tasks)
        for record in small_only.written.workload_visibility
    }
    assert counts == ONE_TASK_EACH


def test_stage_3a_choice_reads_the_size_class_rows_only(small_only, small_only_choices):
    # W-BIG is measured on its own rows, yet the large class has no row and falls back.
    workloads = sorted({record.workload for record in small_only.written.workload_visibility})
    assert (workloads, small_only_choices["large"]) == (["w-big", "w-guru"], (8_000, "rank-greedy", True))
