"""The invariants every producer of hits keeps, the two baseline chunkers and the three graph partitions, over the edge
documents of edge_documents.py and the hand documents of hand_documents.py (.spec/p1-retrieval-build.md,
Behaviour 3 and 8; orchestrator ruling R12g): a hit names its document by the path relative to its workload directory
(for W-GURU the bare file name, which the caller passes as name), every pointer it covers resolves in the original
document (RFC 6901), the hits together cover every operation the document declares, and each hit validates against the
hit data contract. The producers differ in how they cut or project, not in these checks, so the cases pair
producers with documents, each partition of each in at least one case.

A chunker cuts the document's text and reads no unit graph; a partition projects segments of the graph the OpenAPI
adapter builds, so its adapter takes the graph builder. Where each producer's own cuts and covered sets are pinned:
test_window_hits.py and test_recursive_json_hits.py in tests/chunking, test_partition_hits.py and the partition files
here.
"""

import pytest
from edge_documents import TILDE_SLASH_AND_BRACES, UNICODE_AND_CONTROL_CHARACTERS
from hand_documents import EMPTY_AND_NULL, ESCAPES, NO_PATHS, PETSTORE_3, SWAGGER_2, UNICODE_3_1

from jsonrag.contracts import Hit
from p1_retrieval.chunkers import cut_windows, split_recursive_json
from p1_retrieval.partitions import LeafPartition, OperationComponentPartition, OperationPartition, project_hits

W_GURU_NAME = "alerts.example.com__1.0.0__openapi.yaml"


def project(strategy):
    """The hits of the partition over the unit graph of the document, named name."""
    return lambda build_graph, name, document: project_hits(
        graph := build_graph(document, name), strategy().partition(graph)
    )


def window_512(_, name, document):
    return cut_windows(name, document, 32)


def recursive_json(_, name, document):
    return split_recursive_json(name, document, 64)


# The producers and documents are not crossed (.epf3/spec/test-suite-debloat.md, requirement 6): each partition of
# each appears in a case. A chunker cuts text, so each also keeps the document classes whose text is hardest to cut,
# null, false, empty containers and an empty-string value, and a Swagger 2.0 root, plus two documents of its own.
CASES = [
    pytest.param(window_512, EMPTY_AND_NULL, id="window-512-empty-null-false-and-empty-string"),
    pytest.param(window_512, SWAGGER_2, id="window-512-swagger-2-0"),
    pytest.param(window_512, TILDE_SLASH_AND_BRACES, id="window-512-tilde-slash-and-braces"),
    pytest.param(window_512, UNICODE_AND_CONTROL_CHARACTERS, id="window-512-unicode-and-control"),
    pytest.param(recursive_json, EMPTY_AND_NULL, id="recursive-json-empty-null-false-and-empty-string"),
    pytest.param(recursive_json, SWAGGER_2, id="recursive-json-swagger-2-0"),
    pytest.param(recursive_json, UNICODE_AND_CONTROL_CHARACTERS, id="recursive-json-unicode-and-control"),
    pytest.param(recursive_json, ESCAPES, id="recursive-json-keys-rfc-9535-escapes"),
    pytest.param(project(OperationPartition), EMPTY_AND_NULL, id="operation-empty-null-false-and-empty-string"),
    pytest.param(project(OperationComponentPartition), PETSTORE_3, id="operation-component-petstore-3-0"),
    pytest.param(project(OperationComponentPartition), NO_PATHS, id="operation-component-no-operations"),
    pytest.param(project(LeafPartition), UNICODE_3_1, id="leaf-openapi-3-1-unicode-and-tilde-paths"),
]


@pytest.mark.parametrize(("produce", "document"), CASES)
def test_hits_keep_the_document_name_resolve_every_pointer_cover_every_operation_and_validate(
    produce, document, build_graph, unresolved_pointers, uncovered_operations, declared_operations
):
    hits = produce(build_graph, W_GURU_NAME, document.document)
    assert (
        {hit.document for hit in hits} <= {W_GURU_NAME},
        unresolved_pointers(hits, document.document),
        uncovered_operations(hits, declared_operations(document.document)),
        [Hit.model_validate_json(hit.model_dump_json()) for hit in hits] == hits,
    ) == (True, [], [], True)
