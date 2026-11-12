"""recursive-json is LangChain's RecursiveJsonSplitter with convert_lists on and a maximum chunk size of W
o200k_base tokens. Each chunk becomes a hit covering the minimal set of pointers its key paths cover, every
pointer resolving (RFC 6901) in the original document. No chunk exceeds W except a single value the
splitter cannot divide. It reads no unit graph, and every hit validates against the hit data contract
(.spec/p1-retrieval-build.md, Behaviour 3 and 8; ticket criteria 2, 4, 5, 6 and 7).

A chunk's size is the o200k_base count of its hit's text, the text the model receives. Each long text is n
words of "hello", n o200k_base tokens whatever the JSON around it; key names and punctuation are bounded,
not counted. W is 224 throughout, so the splitter's default minimum chunk size is 50.

The splitter walks keys in order. It adds a key's item to the current chunk while the item's size is below
what remains of the maximum, starts a new chunk when the item does not fit and the current chunk has reached
the minimum, and otherwise descends into the item.

- two-operations: the delete operation (at most 165 tokens) fits in the empty chunk; the get operation (at
  least 140) does not fit in the 74 or fewer tokens left, so a new chunk takes get's three leaves, and
  x-audience joins it. The first chunk covers all of delete; the second all of get and /x-audience.
- list-members: the list becomes an object keyed "0" and "1". Member 0 (at most 155 tokens) fits in the
  empty chunk; member 1 (at least 138) does not fit in the 79 or fewer left, so it starts a new chunk.
- long-key-path: get's two 95-word leaves are at most 216 tokens together, under the maximum by
  themselves, but over it with the 11-segment path key above them (at least 25 tokens), so a chunk within
  W holds one leaf.
- short-leaf-before-a-value-that-fits-alone: a 20-word contact (at most 32 tokens with its key path) sits
  below the splitter's minimum, and the 200-word description after it (at most 214 tokens with its key
  path) fits in a chunk of its own but not beside the contact, so a chunk within W holds one of them.
- indivisible-value: a 400-word description cannot be divided, so it is one chunk over W on its own; the
  title and openapi share a second chunk.
- two-indivisible-values: as indivisible-value, with a second 400-word description under an operation;
  every other value is a few tokens.
- inventory: as list-members, with the inventory's kind joining member 1's chunk.

count_indivisible counts the hits still over the maximum, each a single value the splitter cannot divide,
for the runner to report: one per value longer than W.

The edge documents of conftest.py are split at a maximum of 64 tokens, so each spans several chunks.
"""

import pytest
import tiktoken

from jsonrag.contracts import Hit
from p1_retrieval.chunkers import count_indivisible, split_recursive_json

O200K_BASE = tiktoken.get_encoding("o200k_base")
MAXIMUM = 224
SMALL_MAXIMUM = 64


def words(count):
    """A text of count words of "hello": count o200k_base tokens."""
    return " ".join(["hello"] * count)


def size(hit):
    """The hit's text counted in o200k_base tokens."""
    return len(O200K_BASE.encode_ordinary(hit.text))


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

SHORT_LEAF_BEFORE_A_VALUE_THAT_FITS_ALONE = {"info": {"contact": words(20), "description": words(200)}}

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
    "document",
    [
        pytest.param(TWO_OPERATIONS, id="two-operations"),
        pytest.param(LIST_MEMBERS, id="list-members"),
        pytest.param(LONG_KEY_PATH, id="long-key-path"),
        pytest.param(SHORT_LEAF_BEFORE_A_VALUE_THAT_FITS_ALONE, id="short-leaf-before-a-value-that-fits-alone"),
    ],
)
def test_recursive_json_chunk_stays_within_the_maximum_when_every_value_fits(document):
    hits = split_recursive_json("alerts.json", document, MAXIMUM)
    assert [sorted(hit.pointers) for hit in hits if size(hit) > MAXIMUM] == []


def test_recursive_json_chunk_over_the_maximum_is_only_the_value_the_splitter_cannot_divide():
    hits = split_recursive_json("alerts.json", INDIVISIBLE_VALUE, MAXIMUM)
    assert [sorted(hit.pointers) for hit in hits if size(hit) > MAXIMUM] == [["/info/description"]]


@pytest.mark.parametrize(
    ("document", "indivisible"),
    [
        pytest.param(TWO_OPERATIONS, 0, id="no-value-longer-than-the-maximum"),
        pytest.param(INDIVISIBLE_VALUE, 1, id="one-value-longer-than-the-maximum"),
        pytest.param(TWO_INDIVISIBLE_VALUES, 2, id="two-values-longer-than-the-maximum"),
    ],
)
def test_indivisible_values_over_the_maximum_are_counted_one_per_value(document, indivisible):
    hits = split_recursive_json("alerts.json", document, MAXIMUM)
    assert count_indivisible(hits, MAXIMUM) == indivisible


def test_recursive_json_hit_names_the_document_by_its_path_in_the_workload_directory():
    # Orchestrator ruling R12g: a hit names its document by the path relative to its workload directory,
    # for W-GURU the bare file name, which the caller passes as name.
    hits = split_recursive_json("alerts.example.com__1.0.0__openapi.yaml", TWO_OPERATIONS, MAXIMUM)
    assert {hit.document for hit in hits} == {"alerts.example.com__1.0.0__openapi.yaml"}


def test_recursive_json_hits_cover_a_document_that_describes_no_api():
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
