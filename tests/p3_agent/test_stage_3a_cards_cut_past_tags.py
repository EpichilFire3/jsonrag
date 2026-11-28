"""Stage 3a counts the spec cards cut past their tags (.epf3/spec/p3-agent-card.md, Behaviour 7; ticket #101 criteria 4
and 7; ledger ruling "spec card"): the written result carries `cards_cut_past_tags`, the number of cards that needed a
cut beyond their tags, which is more than 800 o200k_base tokens with every tag removed.

Three hand documents of two small operations each, as in test_stage_3a_run.py: one W-SOC, one W-GURU and one W-BIG, each
with one query on its own `/kennels` (or `/alerts`) GET. Two runs, differing in the W-BIG document only:

- heavy: the W-BIG document holds 100 servers, each a long URL of about twenty tokens, so its card is over 800 with
  every tag removed (it has none): one card is cut past its tags.
- tags only: the W-BIG document holds 60 more one-operation operations, each under its own long tag of about twenty
  tokens, so its card is over 800 with its tags and far under it without them: a cut of tags alone, which is not a cut
  past the tags. No card is cut past its tags.

The W-SOC and W-GURU documents are small and their cards need no cut. The vectors are filled first, under the shared
connection guard, as in test_stage_3a_run.py (ledger ruling R9).
"""

import copy
from types import SimpleNamespace

import pytest
import tiktoken

from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.queries import GoldOp, Query
from p3_agent.stage_3a import CORE, HYBRID, Retrieval, Stage3a, run_stage_3a

# Loaded before the connection guard stands, as any run has it loaded before stage 3a.
O200K_BASE = tiktoken.get_encoding("o200k_base")

SOC = "soc-alerts.json"
GURU = "guru-kennels.json"
BIG = "big-kennels.json"
SHAS = {
    SOC: "9d0e1f2a3b4c5d6e9d0e1f2a3b4c5d6e9d0e1f2a3b4c5d6e9d0e1f2a3b4c5d6e",
    GURU: "0e1f2a3b4c5d6e7f0e1f2a3b4c5d6e7f0e1f2a3b4c5d6e7f0e1f2a3b4c5d6e7f",
    BIG: "1f2a3b4c5d6e7f801f2a3b4c5d6e7f801f2a3b4c5d6e7f801f2a3b4c5d6e7f80",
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


def rare_tag(number):
    """The name of the one-operation tag of archive operation number."""
    return f"rarely-used-shelter-archive-grouping-for-old-paper-records-kept-in-the-basement-{number:02d}"


def with_servers(document):
    """The document with 100 servers, each a long URL."""
    document["servers"] = [
        {"url": f"https://region-{number:03d}.shelter.example.org/api/v1/kennel-registry"} for number in range(100)
    ]
    return document


def with_tagged_operations(document):
    """The document with 60 more GET operations, each under a tag of its own."""
    for number in range(60):
        document["paths"][f"/archive{number:02d}"] = {
            "get": {
                "operationId": f"readArchive{number:02d}",
                "tags": [rare_tag(number)],
                "responses": {"200": {"description": "ok"}},
            }
        }
    return document


def documents(big):
    """The three hand documents, W-BIG's the one given."""
    return {
        SOC: two_operations("Alert Desk", "/alerts", "Alerts", "Alert"),
        GURU: two_operations("Kennel Desk", "/kennels", "Kennels", "Kennel"),
        BIG: big,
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


def run(tmp_path_factory, make_hash_embedder, refuse_connections, big):
    """Stage 3a over the hand index with the W-BIG document given, its vectors filled first, under the connection
    guard: the result and the directory it wrote to."""
    graphs = {
        name: OpenApiAdapter().build(copy.deepcopy(document), name, SHAS[name])
        for name, document in documents(big).items()
    }
    out = tmp_path_factory.mktemp("stage-3a-cards")
    cache = FileEmbeddingCache(tmp_path_factory.mktemp("embedding-cache"))
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        core = Retrieval(CORE, make_hash_embedder(), cache, graphs.__getitem__)
        hybrid = Retrieval(HYBRID, make_hash_embedder(), cache, graphs.__getitem__)
        core.prepare([*TASKS, *SOC_QUERIES])
        hybrid.prepare([*TASKS, *SOC_QUERIES])
        result = run_stage_3a(TASKS, SOC_QUERIES, graphs.__getitem__, core, hybrid, out)
    return SimpleNamespace(result=result, out=out)


@pytest.fixture(scope="module")
def heavy(tmp_path_factory, make_hash_embedder, refuse_connections):
    """Stage 3a with a W-BIG card over 800 tokens with every tag removed."""
    big = with_servers(two_operations("Big Kennel Desk", "/kennels", "Kennels", "Kennel"))
    return run(tmp_path_factory, make_hash_embedder, refuse_connections, big)


@pytest.fixture(scope="module")
def tags_only(tmp_path_factory, make_hash_embedder, refuse_connections):
    """Stage 3a with a W-BIG card over 800 tokens with its tags and under it without them."""
    big = with_tagged_operations(two_operations("Big Kennel Desk", "/kennels", "Kennels", "Kennel"))
    return run(tmp_path_factory, make_hash_embedder, refuse_connections, big)


def test_stage_3a_counts_a_card_cut_past_its_tags(heavy):
    assert heavy.result.cards_cut_past_tags == 1


def test_stage_3a_writes_the_count_of_cards_cut_past_their_tags_to_stage_3a_json(heavy):
    written = Stage3a.model_validate_json((heavy.out / "stage_3a.json").read_text(encoding="utf-8"))
    assert written.cards_cut_past_tags == 1


def test_stage_3a_does_not_count_a_card_whose_tags_alone_were_cut(tags_only):
    assert tags_only.result.cards_cut_past_tags == 0
