"""window-512 cuts consecutive windows of a fixed number of o200k_base tokens from the minified document and
emits one hit per window, covering the minimal set of pointers of the leaves the window touches, computed
with the evaluation package's shared locator. It reads no unit graph, and every hit it emits validates
against the hit data contract (.spec/p1-retrieval-build.md, Behaviour 3 and 8; ticket criteria 3, 5, 6
and 7).

The straddle documents and the inventory document have their keys sorted at every level. Each long text is
300 words of "hello": o200k_base reads the first word as one token and each later " hello" as one more, so
the text is 300 tokens whatever the tokenizer makes of the JSON around it. Everything before the first long
text is at most about 55 tokens, and the text between the two long texts at most about 55, so with a window
of 224 tokens the second window, tokens 224 to 447, starts inside the first long text and ends inside the
second. It touches the last three leaves of the first operation (or list member) and the first leaf of the
next. The first one keeps a leaf before its long text that the window does not touch, so it is not wholly
covered, and the deepest node containing the window is /paths/~1alerts, /paths, or /entries.

The edge documents of conftest.py span several windows of 32 tokens each.
"""

import pytest

from jsonrag.contracts import Hit
from p1_retrieval.chunkers import window_hits

HELLO_300 = " ".join(["hello"] * 300)
WINDOW = 224
SMALL_WINDOW = 32

DELETE_ALERT = {
    "deprecated": False,
    "description": HELLO_300,
    "operationId": "deleteAlert",
    "summary": "Delete one alert",
}

TWO_OPERATIONS_OF_ONE_PATH_ITEM = {
    "openapi": "3.0.3",
    "paths": {
        "/alerts": {
            "delete": DELETE_ALERT,
            "get": {"description": HELLO_300, "operationId": "getAlert", "summary": "Show one alert"},
        },
    },
}

OPERATIONS_OF_TWO_PATH_ITEMS = {
    "openapi": "3.0.3",
    "paths": {
        "/alerts": {"delete": DELETE_ALERT},
        "/health": {"get": {"description": HELLO_300, "operationId": "checkHealth", "summary": "Check health"}},
    },
}

# No adapter describes this document: it is neither an API description nor a Postman collection.
INVENTORY = {
    "entries": [
        {"colour": "red", "label": HELLO_300, "sku": "A-1"},
        {"colour": "blue", "label": HELLO_300, "sku": "B-2"},
    ],
    "kind": "inventory",
}


@pytest.mark.parametrize(
    ("document", "straddling"),
    [
        pytest.param(
            TWO_OPERATIONS_OF_ONE_PATH_ITEM,
            [
                "/paths/~1alerts/delete/description",
                "/paths/~1alerts/delete/operationId",
                "/paths/~1alerts/delete/summary",
                "/paths/~1alerts/get/description",
            ],
            id="two-operations-of-one-path-item",
        ),
        pytest.param(
            OPERATIONS_OF_TWO_PATH_ITEMS,
            [
                "/paths/~1alerts/delete/description",
                "/paths/~1alerts/delete/operationId",
                "/paths/~1alerts/delete/summary",
                "/paths/~1health/get/description",
            ],
            id="operations-of-two-path-items",
        ),
    ],
)
def test_window_over_the_end_of_one_operation_and_the_start_of_the_next_covers_pointers_into_both(
    document, straddling
):
    hits = window_hits("alerts.json", document, WINDOW)
    assert sorted(straddling) in [sorted(hit.pointers) for hit in hits]


def test_window_hit_names_the_document_by_its_path_in_the_workload_directory():
    # Orchestrator ruling R12g: a hit names its document by the path relative to its workload directory,
    # for W-GURU the bare file name, which the caller passes as name.
    hits = window_hits("alerts.example.com__1.0.0__openapi.yaml", TWO_OPERATIONS_OF_ONE_PATH_ITEM, WINDOW)
    assert {hit.document for hit in hits} == {"alerts.example.com__1.0.0__openapi.yaml"}


def test_window_hits_cover_a_document_that_describes_no_api():
    hits = window_hits("inventory.json", INVENTORY, WINDOW)
    straddling = ["/entries/0/label", "/entries/0/sku", "/entries/1/colour", "/entries/1/label"]
    assert straddling in [sorted(hit.pointers) for hit in hits]


def test_window_hit_pointer_resolves_in_the_original_document(edge_document, unresolved_pointers):
    hits = window_hits(edge_document.name, edge_document.document, SMALL_WINDOW)
    assert unresolved_pointers(hits, edge_document.document) == []


def test_window_hits_together_cover_every_operation_of_the_document(edge_document, uncovered_operations):
    hits = window_hits(edge_document.name, edge_document.document, SMALL_WINDOW)
    assert uncovered_operations(hits, edge_document.operations) == []


def test_window_hit_validates_against_the_hit_data_contract(edge_document):
    hits = window_hits(edge_document.name, edge_document.document, SMALL_WINDOW)
    assert [Hit.model_validate_json(hit.model_dump_json()) for hit in hits] == hits
