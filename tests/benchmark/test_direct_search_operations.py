"""Which operations direct search finds for a query's text, and their recall@10 (core-promotion spec, Verification and
Addenda 2, 3 and 5): the hits are walked in rank order, a hit outside every operation counts the operations that reach it
in document order, a path match counts the operations under the path, an operation counts once, and recall is taken over
the first 10.

The seams are list_direct_operations and recall_of of scripts/benchmark.py, over documents written here.
"""

import pytest

from jsonrag_eval.queries import GoldOp, Query

CARD = {"Card": {"properties": {"barcode": {"type": "string"}}}}
ANSWERS_CARD = {
    "200": {"description": "Done", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Card"}}}}
}


def operation(operation_id, **keys):
    return {"operationId": operation_id, "responses": {"200": {"description": "Done"}}, **keys}


def document(paths, schemas=None):
    return {
        "openapi": "3.0.3",
        "info": {"title": "Library", "version": "1.0.0"},
        "paths": paths,
        "components": {"schemas": schemas or {}},
    }


def shelf(number):
    return f"/paths/~1shelf{number}/get"


# Eleven operations, their paths in the document in reverse, and one schema that all of them reach.
SHELVES = document(
    {
        f"/shelf{number}": {"get": operation(f"readShelf{number}", responses=ANSWERS_CARD)}
        for number in range(11, 0, -1)
    },
    CARD,
)


@pytest.fixture
def find_operations(benchmark_script, open_documents):
    """The (file, pointer) of each operation direct search finds in the documents, in the order found."""

    def find(documents, text):
        scope = open_documents(documents)
        found = [scope.operations[position] for position in benchmark_script.list_direct_operations(scope, text)]
        return [(entry.file, entry.pointer) for entry in found]

    return find


def in_library(*pointers):
    return [("library.json", pointer) for pointer in pointers]


def test_operations_are_in_the_rank_order_of_their_hits(find_operations):
    library = document(
        {
            "/zoo": {"get": operation("readZoo", description="refund notes")},
            "/alpha": {"post": operation("addAlpha", description="refund policy")},
            "/barn": {"get": operation("readBarn", description=" ".join(["refund"] + ["hello"] * 30))},
        }
    )
    assert find_operations({"library.json": library}, "refund policy") == in_library(
        "/paths/~1alpha/post", "/paths/~1zoo/get", "/paths/~1barn/get"
    )


def test_hit_outside_every_operation_counts_the_operations_that_reach_it_in_document_order(find_operations):
    library = document(
        {
            "/zebra": {"get": operation("readZebra", responses=ANSWERS_CARD)},
            "/apple": {"post": operation("addApple", responses=ANSWERS_CARD)},
            "/other": {"get": operation("readOther")},
            "/mango": {"get": operation("readMango", responses=ANSWERS_CARD)},
        },
        CARD,
    )
    assert find_operations({"library.json": library}, "barcode") == in_library(
        "/paths/~1zebra/get", "/paths/~1apple/post", "/paths/~1mango/get"
    )


def test_operation_found_twice_counts_once_at_its_first_place(find_operations):
    # The scan's own text matches both words. The schema, which both operations reach, matches one.
    library = document(
        {
            "/members": {"get": operation("readMembers", responses=ANSWERS_CARD)},
            "/scan": {"post": operation("addScan", description="barcode reader", responses=ANSWERS_CARD)},
        },
        CARD,
    )
    assert find_operations({"library.json": library}, "barcode reader") == in_library(
        "/paths/~1scan/post", "/paths/~1members/get"
    )


def test_path_match_counts_every_operation_under_the_path(find_operations):
    library = document(
        {
            "/warehouse": {"post": operation("addOne"), "get": operation("readAll")},
            "/members": {"get": operation("readMembers")},
        }
    )
    # The spec gives two operations of one path match no order.
    assert sorted(find_operations({"library.json": library}, "warehouse")) == in_library(
        "/paths/~1warehouse/get", "/paths/~1warehouse/post"
    )


def test_only_the_first_ten_operations_are_found(find_operations):
    assert find_operations({"library.json": SHELVES}, "barcode") == in_library(
        *(shelf(number) for number in range(11, 1, -1))
    )


def test_hits_that_no_operation_reaches_do_not_use_up_the_ten(find_operations):
    # Twelve short matches in schemas nothing refers to rank before the long text of the operation.
    unreached = {f"Loose{number}": {"properties": {"barcode": {"type": "string"}}} for number in range(12)}
    long_text = " ".join(["barcode"] + ["hello"] * 30)
    library = document({"/scan": {"post": operation("addScan", description=long_text)}}, unreached)
    assert find_operations({"library.json": library}, "barcode") == in_library("/paths/~1scan/post")


def test_text_that_matches_nothing_finds_no_operation(find_operations):
    assert find_operations({"library.json": SHELVES}, "submarine") == []


def test_files_of_a_scope_are_searched_together_in_rank_order(find_operations):
    notes = document({"/notes": {"get": operation("readNotes", description="refund notes")}})
    policy = document({"/policy": {"get": operation("readRules", description="refund rules")}})
    assert find_operations({"notes.json": notes, "policy.json": policy}, "refund rules") == [
        ("policy.json", "/paths/~1policy/get"),
        ("notes.json", "/paths/~1notes/get"),
    ]


def ask_for(*paths):
    """A query whose gold operations are the GET operations of the paths in library.json."""
    return Query(
        id="guru-0001",
        workload="w-guru",
        doc="library.json",
        style="llm",
        text="which call reads the shelf",
        gold=tuple(GoldOp(method="GET", path=path, files=("library.json",), equivalents=()) for path in paths),
        gold_pointer=None,
        author="annotator-1",
        scope=("library.json",),
        quartile=1,
    )


# The operations are found in document order: /shelf11 first, /shelf2 tenth, /shelf1 eleventh.
@pytest.mark.parametrize(
    ("gold", "recall"),
    [
        pytest.param(("/shelf11",), 1.0, id="first"),
        pytest.param(("/shelf2",), 1.0, id="tenth"),
        pytest.param(("/shelf1",), 0.0, id="eleventh"),
        pytest.param(("/shelf11", "/shelf1"), 0.5, id="one-of-two"),
    ],
)
def test_recall_is_the_share_of_the_gold_operations_in_the_first_ten(benchmark_script, open_documents, gold, recall):
    scope = open_documents({"library.json": SHELVES})
    positions = {entry.pointer: position for position, entry in enumerate(scope.operations)}
    found = [positions[shelf(number)] for number in range(11, 0, -1)]
    assert benchmark_script.recall_of(ask_for(*gold), scope, found) == pytest.approx(recall)
