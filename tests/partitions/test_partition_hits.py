"""A segment from any of the three graph partitions projects to a hit carrying the document and the minimal
set of pointers its member units cover, from the evaluation package's shared locator helpers, every pointer
resolving (RFC 6901) in the original document (.spec/p1-retrieval-build.md, Behaviour 3; ticket criterion 8;
orchestrator ruling R12g).

The hit's document is the graph's document, the path relative to the workload directory, which for W-GURU
is the bare file name the caller passes. An operation segment's covered set is its own subtree and the
sources of the values it inherits, its $refs left as pointers; a component segment's is its schema. The
literal sets below come from the 3.0 Petstore of hand_documents.py, where every named node has two or more children
and its parent is not wholly covered, so each set is the one minimal set (ruling T5): get and delete under
/pets/{petId} inherit both path-level parameters, put inherits only the second.

For operation and component segments the criterion names the shared segment locator as the source of the
pointers, so each hit's set is also compared with what SegmentLocator gives for that segment (ruling T12).
Leaf segments are checked against their literal leaf in test_leaf_partition.py.
"""

import pytest
from hand_documents import HAND_DOCUMENTS
from pairing import paired

from jsonrag_eval.locators import SegmentLocator
from p1_retrieval.partitions import LeafPartition, OperationComponentPartition, OperationPartition, project_hits

PARTITIONS = [
    pytest.param(OperationPartition, id="operation"),
    pytest.param(OperationComponentPartition, id="operation-component"),
    pytest.param(LeafPartition, id="leaf"),
]
UNIT_PARTITIONS = [
    pytest.param(OperationPartition, id="operation"),
    pytest.param(OperationComponentPartition, id="operation-component"),
]
W_GURU_NAME = "alerts.example.com__1.0.0__openapi.yaml"


def test_unit_segment_hit_covers_the_minimal_pointers_of_its_member_units(build_graph, hand_documents):
    petstore = hand_documents.petstore_3
    graph = build_graph(petstore.document, petstore.name)
    segments = OperationComponentPartition().partition(graph)
    hits = project_hits(graph, segments)
    assert {tuple(segment.units): sorted(hit.pointers) for segment, hit in zip(segments, hits, strict=True)} == {
        ("petstore-3.0.json#/paths/~1pets/get",): ["/paths/~1pets/get"],
        ("petstore-3.0.json#/paths/~1pets/post",): ["/paths/~1pets/post"],
        ("petstore-3.0.json#/paths/~1pets~1{petId}/get",): [
            "/paths/~1pets~1{petId}/get",
            "/paths/~1pets~1{petId}/parameters",
        ],
        ("petstore-3.0.json#/paths/~1pets~1{petId}/delete",): [
            "/paths/~1pets~1{petId}/delete",
            "/paths/~1pets~1{petId}/parameters",
        ],
        ("petstore-3.0.json#/paths/~1pets~1{petId}/put",): [
            "/paths/~1pets~1{petId}/parameters/1",
            "/paths/~1pets~1{petId}/put",
        ],
        ("petstore-3.0.json#/components/schemas/Pet",): ["/components/schemas/Pet"],
        ("petstore-3.0.json#/components/schemas/Problem",): ["/components/schemas/Problem"],
    }


@pytest.mark.parametrize(("strategy", "hand_document"), paired(UNIT_PARTITIONS, HAND_DOCUMENTS))
def test_unit_segment_hit_pointers_are_the_shared_segment_locator_pointers(strategy, hand_document, build_graph):
    graph = build_graph(hand_document.document, hand_document.name)
    segments = strategy().partition(graph)
    locator = SegmentLocator(graph)
    assert [sorted(hit.pointers) for hit in project_hits(graph, segments)] == [
        sorted(locator.locate(segment)) for segment in segments
    ]


@pytest.mark.parametrize(("strategy", "hand_document"), paired(PARTITIONS, HAND_DOCUMENTS))
def test_segment_hit_names_the_document_by_its_workload_path_resolves_and_covers_every_operation(
    strategy, hand_document, build_graph, unresolved_pointers, uncovered_operations, declared_operations
):
    graph = build_graph(hand_document.document, W_GURU_NAME)
    hits = project_hits(graph, strategy().partition(graph))
    assert (
        {hit.document for hit in hits} <= {W_GURU_NAME},
        unresolved_pointers(hits, hand_document.document),
        uncovered_operations(hits, declared_operations(hand_document.document)),
    ) == (True, [], [])
