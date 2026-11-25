"""The invariants every baseline chunker's hits keep, over each edge document of edge_documents.py, each producer and each document in at least one case (.spec/p1-retrieval-build.md,
Behaviour 3 and 8; orchestrator ruling R12g): a hit names its document by the path relative to its workload directory
(for W-GURU the bare file name, which the caller passes as name), every pointer it covers resolves in the original
document, the hits together cover every operation of the document, and each hit validates against the hit data
contract. window-512 and recursive-json differ in how they cut, not in these checks, so each producer is one case.

The edge documents span several windows of 32 tokens and several chunks of 64 tokens. Where each chunker's own cuts
and covered sets are pinned: test_window_hits.py and test_recursive_json_hits.py.
"""

import pytest
from edge_documents import EDGE_DOCUMENTS
from pairing import paired

from jsonrag.contracts import Hit
from p1_retrieval.chunkers import cut_windows, split_recursive_json

W_GURU_NAME = "alerts.example.com__1.0.0__openapi.yaml"

PRODUCERS = [
    pytest.param(lambda name, document: cut_windows(name, document, 32), id="window-512"),
    pytest.param(lambda name, document: split_recursive_json(name, document, 64), id="recursive-json"),
]


@pytest.mark.parametrize(("produce", "edge_document"), paired(PRODUCERS, EDGE_DOCUMENTS))
def test_hits_keep_the_document_name_resolve_every_pointer_cover_every_operation_and_validate(
    produce, edge_document, unresolved_pointers, uncovered_operations
):
    hits = produce(W_GURU_NAME, edge_document.document)
    assert (
        {hit.document for hit in hits},
        unresolved_pointers(hits, edge_document.document),
        uncovered_operations(hits, edge_document.operations),
        [Hit.model_validate_json(hit.model_dump_json()) for hit in hits] == hits,
    ) == ({W_GURU_NAME}, [], [], True)
