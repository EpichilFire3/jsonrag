"""recursive-json is stock LangChain RecursiveJsonSplitter with convert_lists on, a maximum chunk size of W
o200k_base tokens and LangChain's own minimum chunk size for that maximum. No pass re-cuts its chunks, and
chunks over W are counted for the runner to report (orchestrator ruling R18a, amending criterion 2). Each
chunk becomes a hit covering the minimal set of pointers its key paths cover, every pointer resolving (RFC
6901) in the original document. A top-level list is split as LangChain splits it with convert_lists on, as
an object keyed by index; a scalar or null document has no keys to split at and is refused. It reads no
unit graph, and every hit validates against the hit data contract
(.spec/p1-retrieval-build.md, Behaviour 3 and 8; ticket criteria 2, 4, 5, 6 and 7).

A chunk's size is the o200k_base count of its hit's text, the text the model receives. Each long text is n
words of "hello", n o200k_base tokens whatever the JSON around it; key names and punctuation are bounded,
not counted. W is 224 throughout, so the splitter's minimum chunk size is 50.

The splitter walks keys in order. It adds a key's item to the current chunk while the item's size is below
what remains of the maximum, starts a new chunk when the item does not fit and the current chunk has reached
the minimum, and otherwise descends into the item; a value it cannot descend into joins the open chunk. An
item's size leaves out the ancestor keys the chunk nests it in.

- two-operations: the delete operation (at most 165 tokens) fits in the empty chunk; the get operation (at
  least 140) does not fit in the 74 or fewer tokens left, so a new chunk takes get's three leaves, and
  x-audience joins it. The first chunk covers all of delete; the second all of get and /x-audience. Both
  are within W.
- list-members: the list becomes an object keyed "0" and "1". Member 0 (at most 155 tokens) fits in the
  empty chunk; member 1 (at least 138) does not fit in the 79 or fewer left, so it starts a new chunk. Both
  are within W.
- long-key-path: get's two 95-word leaves are at most 217 tokens as an item, so get joins the empty chunk
  whole, but the 11-segment path key it is nested in (at least 26 tokens) puts the chunk over W: one chunk
  over W, left whole.
- short-leaf-first: a 20-word contact (at most 32 tokens with its key path) leaves the chunk under the
  minimum, so the 200-word description (at least 204 tokens), which does not fit in the 196 or fewer left,
  joins it: one chunk over W, left whole.
- indivisible-value: a 400-word description is one chunk over W on its own; title and openapi share a
  second chunk within W.
- two-indivisible-values: as indivisible-value, and the second chunk, still under the minimum, takes the
  second 400-word description too: two chunks over W.
- inventory: as list-members, with the inventory's kind joining member 1's chunk.
- top-level-list: the list becomes an object keyed "0" and "1"; member 0 (at most 155 tokens) fits in the
  empty chunk, member 1 (at least 142) does not fit in the 82 or fewer left and starts a new chunk. The
  pointers name list positions: /0 and /1.
- empty top-level list: it becomes an empty object, the splitter's one chunk stays empty, and LangChain
  drops an empty last chunk, so there is no chunk and no hit.

The edge documents of conftest.py are split at a maximum of 64 tokens, so each spans several chunks.
"""

import pytest

from jsonrag.contracts import Hit
from p1_retrieval.chunkers import count_oversized, split_recursive_json

MAXIMUM = 224
SMALL_MAXIMUM = 64


def words(count):
    """A text of count words of "hello": count o200k_base tokens."""
    return " ".join(["hello"] * count)


TWO_OPERATIONS = {
    "paths": {
        "/alerts": {
            "delete": {"description": words(120), "operationId": "deleteAlert", "summary": "Delete one alert"},
            "get": {"description": words(120), "operationId": "getAlert", "summary": "Show one alert"},
        },
    },
    "x-audience": "internal",
}

LIST_MEMBERS = {
    "paths": {
        "/alerts": {
            "get": {
                "parameters": [
                    {"description": words(120), "in": "query", "name": "since"},
                    {"description": words(120), "in": "header", "name": "tenant"},
                ],
            },
        },
    },
}

LONG_PATH = (
    "/organizations/{organizationId}/projects/{projectId}/environments/{environmentId}"
    "/deployments/{deploymentId}/artifacts/{artifactId}/signatures"
)

LONG_KEY_PATH = {"paths": {LONG_PATH: {"get": {"description": words(95), "summary": words(95)}}}}

SHORT_LEAF_FIRST = {"info": {"contact": words(20), "description": words(200)}}

INDIVISIBLE_VALUE = {"info": {"description": words(400), "title": "Alert service"}, "openapi": "3.0.3"}

TWO_INDIVISIBLE_VALUES = {
    "info": {"description": words(400), "title": "Alert service"},
    "openapi": "3.0.3",
    "paths": {"/alerts": {"get": {"description": words(400), "operationId": "listAlerts"}}},
}

# No adapter describes this document: it is neither an API description nor a Postman collection.
INVENTORY = {
    "entries": [
        {"colour": "red", "label": words(120), "sku": "A-1"},
        {"colour": "blue", "label": words(120), "sku": "B-2"},
    ],
    "kind": "inventory",
}

TOP_LEVEL_LIST = [
    {"colour": "red", "label": words(120), "sku": "A-1"},
    {"colour": "blue", "label": words(120), "sku": "B-2"},
]


@pytest.mark.parametrize(
    ("document", "covered_sets"),
    [
        pytest.param(
            TWO_OPERATIONS,
            [["/paths/~1alerts/delete"], ["/paths/~1alerts/get", "/x-audience"]],
            id="two-operations",
        ),
        pytest.param(
            LIST_MEMBERS,
            [["/paths/~1alerts/get/parameters/0"], ["/paths/~1alerts/get/parameters/1"]],
            id="list-members",
        ),
    ],
)
def test_recursive_json_chunk_covers_the_minimal_pointers_of_its_key_paths(document, covered_sets):
    hits = split_recursive_json("alerts.json", document, MAXIMUM)
    assert sorted(sorted(hit.pointers) for hit in hits) == sorted(sorted(chunk) for chunk in covered_sets)


@pytest.mark.parametrize(
    ("document", "oversized"),
    [
        pytest.param(TWO_OPERATIONS, 0, id="two-operations-within-the-maximum"),
        pytest.param(LIST_MEMBERS, 0, id="list-members-within-the-maximum"),
        pytest.param(LONG_KEY_PATH, 1, id="ancestor-keys-not-counted-by-the-splitter"),
        pytest.param(SHORT_LEAF_FIRST, 1, id="value-joins-a-chunk-under-the-minimum"),
        pytest.param(INDIVISIBLE_VALUE, 1, id="one-value-longer-than-the-maximum"),
        pytest.param(TWO_INDIVISIBLE_VALUES, 2, id="two-values-longer-than-the-maximum"),
    ],
)
def test_stock_chunks_over_the_maximum_are_counted_not_cut(document, oversized):
    hits = split_recursive_json("alerts.json", document, MAXIMUM)
    assert count_oversized(hits, MAXIMUM) == oversized


@pytest.mark.parametrize(
    ("text_words", "oversized"),
    [
        pytest.param([], 0, id="no-hits"),
        pytest.param([223], 0, id="one-below-the-size"),
        pytest.param([224], 0, id="at-the-size"),
        pytest.param([225], 1, id="one-above-the-size"),
        pytest.param([10, 225, 400, 224], 2, id="two-over-among-four"),
    ],
)
def test_count_oversized_counts_the_hits_over_the_size_in_o200k_tokens(text_words, oversized):
    hits = [Hit(document="alerts.json", pointers=("/info/description",), text=words(count)) for count in text_words]
    assert count_oversized(hits, MAXIMUM) == oversized


def test_recursive_json_splits_a_top_level_list_as_an_object_keyed_by_index():
    hits = split_recursive_json("entries.json", TOP_LEVEL_LIST, MAXIMUM)
    assert sorted(sorted(hit.pointers) for hit in hits) == [["/0"], ["/1"]]


def test_recursive_json_emits_no_hit_for_an_empty_top_level_list():
    assert split_recursive_json("entries.json", [], MAXIMUM) == []


@pytest.mark.parametrize(
    "document",
    [
        pytest.param("openapi: 3.0.3", id="string"),
        pytest.param(3, id="number"),
        pytest.param(True, id="boolean"),
        pytest.param(None, id="null"),
    ],
)
def test_recursive_json_refuses_a_scalar_or_null_document(document):
    with pytest.raises(ValueError):
        split_recursive_json("alerts.json", document, MAXIMUM)


def test_recursive_json_hit_names_the_document_by_its_path_in_the_workload_directory():
    # Orchestrator ruling R12g: a hit names its document by the path relative to its workload directory,
    # for W-GURU the bare file name, which the caller passes as name.
    hits = split_recursive_json("alerts.example.com__1.0.0__openapi.yaml", TWO_OPERATIONS, MAXIMUM)
    assert {hit.document for hit in hits} == {"alerts.example.com__1.0.0__openapi.yaml"}


def test_recursive_json_chunks_a_plain_document_no_unit_graph_describes():
    # Criterion 6: split_recursive_json takes only a name, the parsed document and a size, and no unit graph
    # can be built from this document, nor is one passed.
    hits = split_recursive_json("inventory.json", INVENTORY, MAXIMUM)
    assert sorted(sorted(hit.pointers) for hit in hits) == [["/entries/0"], ["/entries/1", "/kind"]]


def test_recursive_json_hit_pointer_resolves_in_the_original_document(edge_document, unresolved_pointers):
    hits = split_recursive_json(edge_document.name, edge_document.document, SMALL_MAXIMUM)
    assert unresolved_pointers(hits, edge_document.document) == []


def test_recursive_json_hits_together_cover_every_operation_of_the_document(edge_document, uncovered_operations):
    hits = split_recursive_json(edge_document.name, edge_document.document, SMALL_MAXIMUM)
    assert uncovered_operations(hits, edge_document.operations) == []


def test_recursive_json_hit_validates_against_the_hit_data_contract(edge_document):
    hits = split_recursive_json(edge_document.name, edge_document.document, SMALL_MAXIMUM)
    assert [Hit.model_validate_json(hit.model_dump_json()) for hit in hits] == hits
