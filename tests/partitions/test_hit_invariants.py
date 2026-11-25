"""The invariants every producer of hits keeps, the two baseline chunkers and the three graph partitions, over the edge
documents of edge_documents.py and the hand documents of hand_documents.py (.spec/p1-retrieval-build.md,
Behaviour 3 and 8; orchestrator ruling R12g): a hit names its document by the path relative to its workload directory
(for W-GURU the bare file name, which the caller passes as name), every pointer it covers resolves in the original
document (RFC 6901), the hits together cover every operation the document declares, and each hit validates against the
hit data contract. The producers differ in how they cut or project, not in these checks, so the producers are one
factor and the documents the other, each partition of each in at least one case.

A chunker cuts the document's text and reads no unit graph; a partition projects segments of the graph the OpenAPI
adapter builds, so its adapter takes the graph builder. Where each producer's own cuts and covered sets are pinned:
test_window_hits.py and test_recursive_json_hits.py in tests/chunking, test_partition_hits.py and the partition files
here.
"""

import pytest
from edge_documents import EDGE_DOCUMENTS
from hand_documents import HAND_DOCUMENTS
from pairing import paired

from jsonrag.contracts import Hit
from p1_retrieval.chunkers import cut_windows, split_recursive_json
from p1_retrieval.partitions import LeafPartition, OperationComponentPartition, OperationPartition, project_hits

W_GURU_NAME = "alerts.example.com__1.0.0__openapi.yaml"


def project(strategy):
    """The hits of the partition over the unit graph of the document, named name."""
    return lambda build_graph, name, document: project_hits(
        graph := build_graph(document, name), strategy().partition(graph)
    )


PRODUCERS = [
    pytest.param(lambda _, name, document: cut_windows(name, document, 32), id="window-512"),
    pytest.param(lambda _, name, document: split_recursive_json(name, document, 64), id="recursive-json"),
    pytest.param(project(OperationPartition), id="operation"),
    pytest.param(project(OperationComponentPartition), id="operation-component"),
    pytest.param(project(LeafPartition), id="leaf"),
]
# The edge documents' Swagger 2.0 root is the hand documents' own, so it is read once.
DOCUMENTS = [*EDGE_DOCUMENTS[:3], *HAND_DOCUMENTS]


@pytest.mark.parametrize(("produce", "document"), paired(PRODUCERS, DOCUMENTS))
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
