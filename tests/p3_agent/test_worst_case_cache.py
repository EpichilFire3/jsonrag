"""The preflight's worst-case picks, cached by corpus and code (p3_agent.worst_case.cached_worst_case_picks): a read
gives the picks the search gives; a new document, a changed document or changed code is a new key; and a cache naming an
operation the graphs do not hold, or a pick whose measure is no longer the one recorded, is searched again.

The graphs are two hand documents built through the real adapter, one a workload: W-GURU's with a long-described GET,
a POST whose body reaches a two-component chain, and a short GET; W-BIG's with two operations.
"""

import copy
import json

import pytest

from jsonrag.openapi import OpenApiAdapter
from p3_agent.worst_case import (
    Found,
    RenderPick,
    cached_worst_case_picks,
    code_digest,
    measure_pick,
    picks_key,
    worst_case_picks,
)

CODE = "c0de" * 16


def described(words):
    return " ".join(["word"] * words)


GURU = {
    "openapi": "3.0.3",
    "info": {"title": "Guru Desk", "version": "1.0.0"},
    "paths": {
        "/notes": {
            "get": {
                "operationId": "listNotes",
                "description": described(300),
                "responses": {"200": {"description": "ok"}},
            },
            "post": {
                "operationId": "addNote",
                "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Note"}}}},
                "responses": {"200": {"description": "ok"}},
            },
        },
        "/ping": {"get": {"operationId": "ping", "responses": {"200": {"description": "ok"}}}},
    },
    "components": {
        "schemas": {
            "Note": {"type": "object", "properties": {"tag": {"$ref": "#/components/schemas/Tag"}}},
            "Tag": {"type": "object", "properties": {"name": {"type": "string"}}},
        }
    },
}
BIG = {
    "openapi": "3.0.3",
    "info": {"title": "Big Carts", "version": "1.0.0"},
    "paths": {
        "/carts": {
            "get": {
                "operationId": "listCarts",
                "description": described(80),
                "responses": {"200": {"description": "ok"}},
            },
            "delete": {"operationId": "dropCarts", "responses": {"200": {"description": "ok"}}},
        }
    },
}
SHAS = {"guru-desk.json": "a" * 64, "big-carts.json": "b" * 64}


def build_graphs(guru=GURU, guru_sha=SHAS["guru-desk.json"]):
    adapter = OpenApiAdapter()
    return {
        "w-guru": [adapter.build(copy.deepcopy(guru), "guru-desk.json", guru_sha)],
        "w-big": [adapter.build(copy.deepcopy(BIG), "big-carts.json", SHAS["big-carts.json"])],
    }


def named(picks):
    """Each pick by what it names: its type, workload, document and operation or ranking."""
    out = []
    for pick in picks:
        graph = getattr(pick, "graph", None) or pick.found.graph
        out.append(
            (
                type(pick).__name__,
                getattr(pick, "workload", ""),
                graph.document,
                getattr(pick, "kind", ""),
                pick.found.operation if hasattr(pick, "found") else getattr(pick, "ranking", ()),
            )
        )
    return out


def guru_record(records, kind):
    """W-GURU's cached record of one render kind."""
    return next(record for record in records if record.get("workload") == "w-guru" and record.get("kind") == kind)


@pytest.fixture
def graphs():
    return build_graphs()


@pytest.fixture
def cache_file(graphs, tmp_path):
    """The one cache file a first call writes."""
    cached_worst_case_picks(graphs, tmp_path, CODE)
    return tmp_path / f"{picks_key(graphs, CODE)}.json"


def test_first_call_writes_the_picks_under_their_key(cache_file):
    assert cache_file.exists()


def test_cached_picks_are_the_searched_picks(graphs, cache_file, tmp_path):
    assert named(cached_worst_case_picks(graphs, tmp_path, CODE)) == named(worst_case_picks(graphs))


def test_cached_picks_take_the_current_graphs(graphs, cache_file, tmp_path):
    fresh = build_graphs()
    picks = cached_worst_case_picks(fresh, tmp_path, CODE)
    documents = {id(graph) for workload in fresh.values() for graph in workload}
    assert all(id(getattr(pick, "graph", None) or pick.found.graph) in documents for pick in picks)


def test_changed_document_is_a_new_key(graphs):
    assert picks_key(build_graphs(guru_sha="c" * 64), CODE) != picks_key(graphs, CODE)


def test_changed_code_is_a_new_key(graphs):
    assert picks_key(graphs, "d" * 64) != picks_key(graphs, CODE)


def test_code_digest_changes_with_a_file(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    (package / "module.py").write_text("A = 1\n")
    before = code_digest([package])
    (package / "module.py").write_text("A = 2\n")
    assert code_digest([package]) != before


def test_cache_naming_a_missing_operation_is_searched_again(graphs, cache_file, tmp_path):
    records = json.loads(cache_file.read_text())
    render = guru_record(records, "deepest reference chain")
    render["operation"] = "guru-desk.json#/paths/~1gone/get"
    cache_file.write_text(json.dumps(records))
    assert named(cached_worst_case_picks(graphs, tmp_path, CODE)) == named(worst_case_picks(graphs))


def test_cache_whose_measure_moved_is_searched_again(graphs, cache_file, tmp_path):
    """A recorded pick that is no longer the worst case by its own measure: the cache points at the short GET /ping."""
    records = json.loads(cache_file.read_text())
    render = guru_record(records, "largest unexpanded render")
    render["operation"] = "guru-desk.json#/paths/~1ping/get"
    cache_file.write_text(json.dumps(records))
    assert named(cached_worst_case_picks(graphs, tmp_path, CODE)) == named(worst_case_picks(graphs))


def test_consistent_cache_is_read_not_searched(graphs, cache_file, tmp_path):
    """A recorded pick with its own measure stands: the read takes the cache's word and does not search."""
    records = json.loads(cache_file.read_text())
    render = guru_record(records, "largest unexpanded render")
    render["operation"] = "guru-desk.json#/paths/~1ping/get"
    render["measure"] = None
    planted = RenderPick(
        "w-guru", "largest unexpanded render", Found(graphs["w-guru"][0], "guru-desk.json#/paths/~1ping/get")
    )
    render["measure"] = measure_pick(planted)
    cache_file.write_text(json.dumps(records))
    picks = cached_worst_case_picks(graphs, tmp_path, CODE)
    assert "guru-desk.json#/paths/~1ping/get" in [pick.found.operation for pick in picks if hasattr(pick, "found")]
