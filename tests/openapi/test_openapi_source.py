"""The unit graph's link to its source: it records the sha256 of its source document and reads the
parsed document by JSON Pointer; the parsed document is not part of the serialised graph; a graph
read back from disk re-attaches its source by loading it from its URI and refuses, naming both
digests, when the sha256 differs (.spec/p1-harness-core.md, requirement 5; ticket criterion 10).

The sha256 of a source document is that of its file's bytes, computed here with hashlib over the
bytes the test wrote (ledger ruling R13). The refusal is the builtin ValueError, its message naming
both digests (Bundle, round 2); the tests match the digests, not the wording.
"""

import hashlib
import json

import pytest

from jsonrag.contracts import UnitGraph
from jsonrag.loader import load, reattach
from jsonrag.openapi import OpenApiAdapter

U3 = "petstore-3.0.json"
SHA_A = "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
SHA_B = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

ORIGINAL = json.dumps(
    {
        "openapi": "3.0.3",
        "info": {"title": "Pets", "version": "1.0.0"},
        "paths": {"/pets": {"get": {"operationId": "listPets", "responses": {"200": {"description": "Pets"}}}}},
    },
    indent=2,
).encode()
CHANGED = json.dumps(
    {
        "openapi": "3.0.3",
        "info": {"title": "Pets and owners", "version": "1.0.1"},
        "paths": {"/pets": {"get": {"operationId": "listPets", "responses": {"200": {"description": "Pets"}}}}},
    },
    indent=2,
).encode()


def build_loaded(path):
    source = load(path)
    return OpenApiAdapter().build(source.document, source.uri, source.sha256)


def naming_both(first, second):
    """A pattern matching a message that names both digests, in either order, whatever its wording."""
    return f"(?s)(?=.*{first})(?=.*{second})"


def read_back(graph, tmp_path):
    """The graph written to disk as JSON and read back, as a stored artifact is."""
    stored = tmp_path / "graph.json"
    stored.write_text(graph.model_dump_json(), encoding="utf-8")
    return UnitGraph.model_validate_json(stored.read_text(encoding="utf-8"))


def test_unit_graph_records_the_sha256_of_its_source_document(tmp_path):
    path = tmp_path / "pets.json"
    path.write_bytes(ORIGINAL)
    graph = build_loaded(path)
    assert graph.sha256 == hashlib.sha256(ORIGINAL).hexdigest()


@pytest.mark.parametrize(
    ("pointer", "node"),
    [
        pytest.param("/paths/~1pets~1{petId}/get/security", [], id="empty-array-leaf"),
        pytest.param("/components/schemas/Pet/required/1", "name", id="array-member"),
        pytest.param(
            "/paths/~1pets/get/responses/200/content/application~1json/schema/items",
            {"$ref": "#/components/schemas/Pet"},
            id="escaped-slash-and-reference-object",
        ),
        pytest.param(
            "/components/parameters/Limit",
            {"name": "limit", "in": "query", "required": False, "schema": {"type": "integer", "maximum": 100}},
            id="unit-subtree",
        ),
    ],
)
def test_unit_graph_reads_the_parsed_source_by_json_pointer(pointer, node, golden_document):
    graph = OpenApiAdapter().build(golden_document(U3), U3, SHA_A)
    assert graph.resolve(pointer) == node


def test_serialised_unit_graph_carries_no_source_document(golden_document):
    graph = OpenApiAdapter().build(golden_document(U3), U3, SHA_A)
    assert set(json.loads(graph.model_dump_json())) == {"schema_version", "document", "sha256", "units", "diagnostics"}


def test_graph_read_back_from_disk_reattaches_its_unchanged_source(tmp_path):
    path = tmp_path / "pets.json"
    path.write_bytes(ORIGINAL)
    stored = read_back(build_loaded(path), tmp_path)
    reattach(stored)
    assert stored.resolve("/info/title") == "Pets"


def test_graph_read_back_from_disk_refuses_a_changed_source_naming_both_digests(tmp_path):
    path = tmp_path / "pets.json"
    path.write_bytes(ORIGINAL)
    stored = read_back(build_loaded(path), tmp_path)
    path.write_bytes(CHANGED)
    recorded, current = hashlib.sha256(ORIGINAL).hexdigest(), hashlib.sha256(CHANGED).hexdigest()
    with pytest.raises(ValueError, match=naming_both(recorded, current)):
        reattach(stored)


def test_attach_refuses_a_document_with_another_digest_naming_both(golden_document):
    graph = OpenApiAdapter().build(golden_document(U3), U3, SHA_A)
    with pytest.raises(ValueError, match=naming_both(SHA_A, SHA_B)):
        graph.attach(golden_document(U3), SHA_B)
