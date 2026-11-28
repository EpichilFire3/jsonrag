"""Stage 3a over a fixture index (.epf3/spec/p3-agent-card.md, Behaviour 6, 12, 13, 14 and 42; ticket #101 criteria
5 to 7).

Stage 3a makes no LLM call. It ranks each P3 task's document with the retrieval core, measures visibility per size class
(Addendum 1 Behaviour 57 and 58: at most 100 operations is small, more is large) under list budget {4k, 8k, 16k} x
division rule {rank-greedy, equal split}, chooses one pair per class (a class with no P3 task falls back to 8k with
rank-greedy, Failure 66), and reports recall@10 for the retrieval core and multi-view.none.hybrid on W-SOC and for the
core on the P3 tasks; its results are written when it ends. Every hand document here is small, so the large class has
no task.

The index is three hand documents of two small operations each, built through the real OpenAPI adapter: one W-SOC
document, one W-GURU and one W-BIG. Each query names one gold operation of its own document, so with at most a few
pieces per scope every gold operation is among the top 10 whatever the ranker: recall@10 is 1.0 for every query. Each
P3 task's gold field is its gold operation's own description, so a list that renders the operation shows it; every
operation renders far under every share, so every rate is 1.0 and the rule picks the smallest budget, 4k, and
rank-greedy.

The embedder is the shared deterministic hash embedder (tests/conftest.py), the external boundary Retrieval declares,
and the cache a file cache in a temporary directory. The run start fills the missing vectors before stage 3a (Data flow,
Run start 4), so the fixture calls prepare on every query first (ledger ruling R9). The whole fill and stage run under
the shared connection guard, which refuses every network connection. The results files are read as the Stage3a contract
in JSON and as a table of one header row and one row per visibility record, per size class and per workload (ledger
rulings R7 and R24).
"""

import copy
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
BIG = "big-kennels.json"
SHAS = {
    SOC: "1f2e3d4c5b6a79881f2e3d4c5b6a79881f2e3d4c5b6a79881f2e3d4c5b6a7988",
    GURU: "2a3b4c5d6e7f80912a3b4c5d6e7f80912a3b4c5d6e7f80912a3b4c5d6e7f8091",
    BIG: "3c4d5e6f7a8b9c0d3c4d5e6f7a8b9c0d3c4d5e6f7a8b9c0d3c4d5e6f7a8b9c0d",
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


DOCUMENTS = {
    SOC: two_operations("Alert Desk", "/alerts", "Alerts", "Alert"),
    GURU: two_operations("Kennel Desk", "/kennels", "Kennels", "Kennel"),
    BIG: two_operations("Big Kennel Desk", "/kennels", "Kennels", "Kennel"),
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


TASKS = [
    query("guru-0001", "w-guru", "llm", GURU, "/kennels", "/paths/~1kennels/get/description"),
    query("big-0001", "w-big", "llm", BIG, "/kennels", "/paths/~1kennels/get/description"),
]
SOC_QUERIES = [query("soc-0001", "w-soc", "benchmark", SOC, "/alerts", None)]


@pytest.fixture(scope="module")
def stage(tmp_path_factory, make_hash_embedder, refuse_connections):
    """Stage 3a over the hand index, its vectors filled first, all under the connection guard: the result, the
    directory it wrote to and the connections refused."""
    graphs = {
        name: OpenApiAdapter().build(copy.deepcopy(document), name, SHAS[name]) for name, document in DOCUMENTS.items()
    }
    out = tmp_path_factory.mktemp("stage-3a")
    cache = FileEmbeddingCache(tmp_path_factory.mktemp("embedding-cache"))
    with pytest.MonkeyPatch.context() as patch:
        refused = refuse_connections(patch)
        core = Retrieval(CORE, make_hash_embedder(), cache, graphs.__getitem__)
        hybrid = Retrieval(HYBRID, make_hash_embedder(), cache, graphs.__getitem__)
        core.prepare([*TASKS, *SOC_QUERIES])
        hybrid.prepare([*TASKS, *SOC_QUERIES])
        result = run_stage_3a(TASKS, SOC_QUERIES, graphs.__getitem__, core, hybrid, out)
    return SimpleNamespace(result=result, out=out, refused=refused)


def test_stage_3a_reports_w_soc_recall_at_10_for_the_retrieval_core_and_hybrid(stage):
    soc = [recall for recall in stage.result.recalls if recall.workload == "w-soc"]
    assert (
        len({recall.cell for recall in soc}),
        sorted(recall.queries for recall in soc),
        sorted(recall.recall_at_10 for recall in soc),
    ) == (2, [1, 1], pytest.approx([1.0, 1.0]))


def test_stage_3a_reports_the_retrieval_cores_recall_at_10_on_each_p3_workload(stage):
    # One record per P3 workload, the core's alone: hybrid is reported on W-SOC only.
    p3 = sorted((recall.workload, recall.queries) for recall in stage.result.recalls if recall.workload != "w-soc")
    assert p3 == [("w-big", 1), ("w-guru", 1)]


def test_stage_3a_reports_full_recall_at_10_on_scopes_of_fewer_than_10_pieces(stage):
    p3 = [recall.recall_at_10 for recall in stage.result.recalls if recall.workload != "w-soc"]
    assert p3 == pytest.approx([1.0, 1.0])


def test_stage_3a_chooses_the_smallest_budget_when_every_rate_is_full(stage):
    # Both P3 documents are small, so the small class is measured and every rate is 1.0. The large class has no task;
    # its fallback is pinned in test_stage_3a_size_class_report.py.
    small = next(choice for choice in stage.result.choices if choice.size_class == "small")
    assert (small.budget, small.rule, small.is_fallback) == (4_000, "rank-greedy", False)


def test_stage_3a_writes_its_result_to_stage_3a_json(stage):
    written = Stage3a.model_validate_json((stage.out / "stage_3a.json").read_text(encoding="utf-8"))
    assert written == stage.result


def test_stage_3a_writes_one_visibility_row_per_size_class_and_per_workload_budget_and_rule(stage):
    # Three list budgets x two division rules for the one size class with tasks (both documents are small) and for each
    # of the two workloads (W-GURU and W-BIG, kept for the record), under one header row: 1 + 6 + 2 x 6.
    lines = (stage.out / "visibility.tsv").read_text(encoding="utf-8").removesuffix("\n").split("\n")
    assert len(lines) == 19


def test_stage_3a_opens_no_network_connection(stage):
    assert stage.refused == []
