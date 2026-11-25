"""A pinned operation's reduced copy renders it as the full W-BIG document does (.spec/p2-assembly-card.md, Addendum 9,
Technical constraints: render time, as Addendum 10 replaces it: "from a locally built reduced copy, under the gitignored
corpus directory, holding the operation and only the components it reaches"; ticket #87).

The copies are never committed; they live under eval/corpus/data/render_time/ and are built from the W-BIG corpus
(Addendum 10, requirement 88). The real-data test reads the corpus, so a copy missing there is built from it first
(ensure_copies), and with the corpus present every copy is then there. The reduction and the build run in the wide run too,
on a hand document and a hand W-BIG corpus.

The copy holds the operation, its path-level parameters and every component the two reach, so under every reference
policy its render of the pinned operation is the full document's, in every serialisation: a component the reduction
missed would leave the render-time check timing a smaller render than the run makes. The full document is read for real
from the built corpus through the shared corpus_root and build_loaded fixtures, the way the suite loads a workload's
document (the loader, named by its path relative to the workload, then the adapter rooted there), so its uri is the
document's own name, the name the copy is read under.
"""

import copy
import json
import tempfile
from pathlib import Path

import pytest
from filelock import FileLock

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import render_operation
from p2_assembly.render_time import PINNED, ensure_copies, load_copy, reduce_document

W_BIG = ["github_api.github.com.json", "kubernetes_swagger.json", "stripe_spec3.json"]
POLICIES = ["deref-control", "pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
BUILD_LOCK = Path(tempfile.gettempdir()) / "json-rag-render-time-copies.lock"


# The real documents are the real-data tier's: a copy built from the full Stripe, GitHub and Kubernetes documents renders
# the pinned operation as they do. The reduction itself is checked on a hand document below, where the wide run runs it.


@pytest.mark.realdata
@pytest.mark.parametrize("document", W_BIG)
def test_the_reduced_copy_renders_the_pinned_operation_as_the_full_document_does(document, corpus_root, build_loaded):
    with FileLock(str(BUILD_LOCK)):  # the lock the render-time check builds under, so no two workers build at once
        is_ready = ensure_copies()
    assert is_ready is True, "the corpus is present, so every missing copy is built from it"
    workload = corpus_root / "w-big"
    full = build_loaded(workload, document, OpenApiAdapter(root=workload)).graph
    operation = PINNED[document]
    expected = {policy: render_operation(full, operation, policy) for policy in POLICIES}
    reduced = load_copy(document)
    assert {policy: render_operation(reduced, operation, policy) for policy in POLICIES} == expected


CHAIN_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand chain", "version": "1.0.0"},
    "paths": {
        "/orders": {
            "parameters": [{"$ref": "#/components/parameters/Limit"}],
            "get": {
                "operationId": "listOrders",
                "responses": {
                    "200": {
                        "description": "ok",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Order"}}},
                    }
                },
            },
            "post": {"operationId": "createOrder", "responses": {"201": {"description": "created"}}},
        },
        "/other": {"get": {"operationId": "other", "responses": {"200": {"description": "ok"}}}},
    },
    "components": {
        "parameters": {"Limit": {"name": "limit", "in": "query", "schema": {"type": "integer"}}},
        "schemas": {
            "Order": {
                "type": "object",
                "properties": {
                    "item": {"$ref": "#/components/schemas/Item"},
                    "gone": {"$ref": "#/components/schemas/Gone"},
                },
            },
            "Item": {"type": "object", "properties": {"parent": {"$ref": "#/components/schemas/Item"}}},
            "Unreached": {"type": "string"},
        },
    },
}
CHAIN_OPERATION = "chain.json#/paths/~1orders/get"


def test_a_reduced_copy_holds_the_operation_its_path_level_parameters_and_only_the_components_they_reach():
    reduced = reduce_document(copy.deepcopy(CHAIN_DOCUMENT), CHAIN_OPERATION)
    assert (
        sorted(reduced["paths"]["/orders"]),
        list(reduced["paths"]),
        sorted(reduced["components"]["schemas"]),
        sorted(reduced["components"]["parameters"]),
    ) == (["get", "parameters"], ["/orders"], ["Item", "Order"], ["Limit"])


def test_a_reduced_copy_leaves_a_reference_that_names_nothing_dangling_as_the_document_does():
    reduced = reduce_document(copy.deepcopy(CHAIN_DOCUMENT), CHAIN_OPERATION)
    assert reduced["components"]["schemas"]["Order"]["properties"]["gone"] == {"$ref": "#/components/schemas/Gone"}


def test_a_reduced_copy_renders_the_operation_under_every_policy_as_the_full_document_does():
    full = OpenApiAdapter().build(copy.deepcopy(CHAIN_DOCUMENT), "chain.json", "0" * 64)
    reduced = OpenApiAdapter().build(
        reduce_document(copy.deepcopy(CHAIN_DOCUMENT), CHAIN_OPERATION), "chain.json", "1" * 64
    )
    assert {policy: render_operation(reduced, CHAIN_OPERATION, policy) for policy in POLICIES} == {
        policy: render_operation(full, CHAIN_OPERATION, policy) for policy in POLICIES
    }


@pytest.fixture
def hand_big_corpus(tmp_path, monkeypatch):
    """A W-BIG workload of the one hand document, the render-time module's corpus, copies directory and pins pointed at it,
    so the copy builder reads no real document."""
    workload = tmp_path / "corpus" / "w-big"
    workload.mkdir(parents=True)
    (workload / "chain.json").write_text(json.dumps(CHAIN_DOCUMENT), encoding="utf-8")
    monkeypatch.setattr("p2_assembly.render_time.CORPUS", tmp_path / "corpus")
    monkeypatch.setattr("p2_assembly.render_time.COPIES", tmp_path / "copies")
    monkeypatch.setattr("p2_assembly.render_time.PINNED", {"chain.json": CHAIN_OPERATION})
    return tmp_path / "copies"


def test_a_missing_copy_is_built_from_the_corpus_when_the_corpus_is_there(hand_big_corpus, capsys):
    assert (ensure_copies(), (hand_big_corpus / "chain.json.gz").is_file()) == (True, True)


def test_copies_already_on_disk_are_ready_without_the_corpus(hand_big_corpus):
    hand_big_corpus.mkdir()
    (hand_big_corpus / "chain.json.gz").write_bytes(b"")
    assert (ensure_copies(), (hand_big_corpus / "chain.json.gz").read_bytes()) == (True, b"")  # not built again


def test_a_built_copy_renders_the_pinned_operation_as_the_document_does(hand_big_corpus, capsys):
    ensure_copies()
    full = OpenApiAdapter().build(copy.deepcopy(CHAIN_DOCUMENT), "chain.json", "0" * 64)
    built = load_copy("chain.json")
    assert {policy: render_operation(built, CHAIN_OPERATION, policy) for policy in POLICIES} == {
        policy: render_operation(full, CHAIN_OPERATION, policy) for policy in POLICIES
    }


def test_a_missing_copy_with_no_corpus_to_build_it_from_is_not_ready(hand_big_corpus, tmp_path, monkeypatch):
    monkeypatch.setattr("p2_assembly.render_time.CORPUS", tmp_path / "no-corpus")
    assert ensure_copies() is False
