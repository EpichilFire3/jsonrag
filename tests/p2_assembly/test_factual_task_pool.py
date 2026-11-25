"""The factual pool and the enum question with no decoy, on a hand-built corpus (.spec/p2-assembly-card.md,
Addendum 5, requirements 60 and 61; Behaviour 14).

The factual tasks come from the gold operations of every W-GURU query, whichever phase's tasks it was. An enum
question is answered false about half the time, with a value taken from another enum in the same document that is
not a member; when the document holds no such value, the question names a member and its answer is true.

The tests share one corpus, laid out as the built corpus is, written under a temporary root: <corpus>/w-guru holds one specification
beside queries.jsonl (one query whose gold operations are the specification's four operations), query_meta.jsonl,
an empty gold_equiv.jsonl and validation.jsonl, a sample.json of its own recording the specification's quartile
(load_queries refuses a W-GURU query whose document has no quartile). Nothing is read from the built corpus.
The specification's only enum is ["open", "closed"], repeated in each operation, so the document holds no value
outside its members. Every fact sits at reference depth 0 and the corpus holds at most a few per
operation, so the depth is short and the generator takes every fact it can hold within at most 2 per operation.
The query id is a hand-written one: select_factual_tasks reads no task file of phase 0, so a query is the same
whichever phase's it was.
"""

import json

import pytest

from p2_assembly.factual_tasks import select_factual_tasks

QUERY_ID = "toy-query-1"
DOCUMENT = "toy.example__1.0.0__openapi.json"
TOY_PATHS = ("/toys/alpha", "/toys/bravo", "/toys/charlie", "/toys/delta")
MEMBERS = ["open", "closed"]
SAMPLE = {"docs": [{"doc": DOCUMENT, "quartile": 1}], "expansion_2026_11_11": {"docs": []}}


def toy_specification():
    """An OpenAPI 3.0.3 document of four POST operations, each with a request body whose status enum is MEMBERS."""
    operation = {
        "requestBody": {
            "content": {"application/json": {"schema": {"properties": {"status": {"enum": list(MEMBERS)}}}}}
        },
        "responses": {"200": {"description": "OK"}},
    }
    return {
        "openapi": "3.0.3",
        "info": {"title": "Toy", "version": "1.0.0"},
        "paths": {path: {"post": operation} for path in TOY_PATHS},
    }


def write_lines(path, rows):
    """rows as JSON Lines, one object per line; an empty file for no rows."""
    path.write_text("".join(f"{json.dumps(row)}\n" for row in rows), encoding="utf-8")


def build_hand_corpus(root, query_id):
    """A corpus at root whose W-GURU workload is the toy specification and one query on its four operations."""
    workload = root / "w-guru"
    workload.mkdir(parents=True)
    (workload / DOCUMENT).write_text(json.dumps(toy_specification(), indent=2), encoding="utf-8")
    query = {
        "id": query_id,
        "workload": "w-guru",
        "doc": DOCUMENT,
        "style": "llm",
        "query": "Create a toy with a status.",
        "gold_ops": [["POST", path] for path in TOY_PATHS],
        "gold_pointer": None,
    }
    write_lines(workload / "queries.jsonl", [query])
    write_lines(workload / "query_meta.jsonl", [{"id": query_id, "kind": "op", "persona": None, "author": "claude"}])
    write_lines(workload / "gold_equiv.jsonl", [])
    write_lines(workload / "validation.jsonl", [])
    (workload / "sample.json").write_text(json.dumps(SAMPLE, indent=2), encoding="utf-8")
    return root


def operation_method_and_path(operation):
    """The lower-case method and the unescaped path of an operation id "<doc>#/paths/<path>/<method>"."""
    pointer = operation.split("#", 1)[1]
    path_item_pointer, method = pointer.rsplit("/", 1)
    path = path_item_pointer[len("/paths/") :].replace("~1", "/").replace("~0", "~")
    return method.lower(), path


@pytest.fixture(scope="module")
def selection(tmp_path_factory):
    """The factual selection of a hand corpus whose one query is on the toy document's four operations."""
    return select_factual_tasks(build_hand_corpus(tmp_path_factory.mktemp("hand-corpus"), QUERY_ID))


def test_gold_operations_of_a_query_give_factual_tasks(selection):
    assert sorted({operation_method_and_path(task.operation) for task in selection.tasks}) == [
        ("post", "/toys/alpha"),
        ("post", "/toys/bravo"),
        ("post", "/toys/charlie"),
        ("post", "/toys/delta"),
    ]


def test_enum_question_with_no_decoy_in_its_document_is_answered_true(selection):
    assert {task.answer for task in selection.tasks if task.kind == "enum"} == {True}


def test_enum_question_with_no_decoy_in_its_document_names_a_member(selection):
    assert sorted({task.subject for task in selection.tasks if task.kind == "enum"} - {"open", "closed"}) == []
