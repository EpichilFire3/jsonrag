"""Shared by the graph partition tests (.spec/p1-retrieval-build.md, Behaviour 3 and 8).

The operation, operation+component and leaf partitions read the unit graph, so each test builds its graph
from a hand-written API description through the real OpenAPI adapter, the way tests/openapi does, named by
the path a workload directory would give it: that name is the document part of every unit id and the
document a hit carries (orchestrator ruling R12g). The adapter gets a deep copy, so no test can change a
document another test reads.

The pointer oracles (RFC 6901 resolution, the leaf walk, unresolved_pointers and uncovered_operations) are
tests/conftest.py's, shared with the chunking and OpenAPI tests. The two checks only these tests make are
built on them here, handed out by fixtures:

- declared_operations: an operation is the subtree /paths/<path>/<method> for the eight HTTP methods (R13a);
  a path key starting with x- is an extension, not a path.
- leaf_of: a hit covers a leaf when one of its pointers is the leaf or contains it, comparing whole reference
  tokens. A minimal set names a wholly covered subtree by its root, so the hit of a leaf that is the only
  member of its parent may name that parent; the one document leaf a hit covers is the check that holds
  either way.

The hand documents are in hand_documents.py.
"""

import copy
from types import SimpleNamespace

import pytest
from hand_documents import EMPTY_AND_NULL, ESCAPES, NO_PATHS, PETSTORE_3, REFERENCES, SWAGGER_2, UNICODE_3_1

from jsonrag.openapi import OpenApiAdapter

SHA = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")


def build_graph(document, uri):
    """The unit graph the OpenAPI adapter builds from a copy of the document, named uri."""
    return OpenApiAdapter().build(copy.deepcopy(document), uri, SHA)


@pytest.fixture(name="build_graph", scope="session")
def build_graph_fixture():
    """build_graph, for tests: the adapter's unit graph of a hand document under a name."""
    return build_graph


@pytest.fixture(name="leaf_of", scope="session")
def leaf_of_fixture(json_pointers):
    """leaf_of, for tests: the one document leaf a hit's pointers cover, or a tuple of every leaf they cover
    when that is not exactly one, so a hit covering none or several shows as what it covers."""

    def leaf_of(document, hit):
        covered = tuple(
            leaf
            for leaf in json_pointers.document_leaves(document)
            if any(json_pointers.contains(pointer, leaf) for pointer in hit.pointers)
        )
        return covered[0] if len(covered) == 1 else covered

    return leaf_of


@pytest.fixture(name="declared_operations", scope="session")
def declared_operations_fixture(json_pointers):
    """declared_operations, for tests: the pointer of every operation a document declares,
    /paths/<path>/<method>."""

    def declared_operations(document):
        return [
            f"/paths/{json_pointers.escape(path)}/{method}"
            for path, item in document.get("paths", {}).items()
            if isinstance(item, dict) and not str(path).startswith("x-")
            for method in item
            if method in METHODS
        ]

    return declared_operations


@pytest.fixture(scope="session")
def hand_documents():
    """Every hand document by attribute, for a test that reads one in particular. No test changes one: the
    adapter only ever sees a copy."""
    return SimpleNamespace(
        petstore_3=PETSTORE_3,
        swagger_2=SWAGGER_2,
        references=REFERENCES,
        escapes=ESCAPES,
        empty_and_null=EMPTY_AND_NULL,
        no_paths=NO_PATHS,
        unicode_3_1=UNICODE_3_1,
    )
