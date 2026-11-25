"""The operation partition emits one segment per method and path, and an operation segment carries the
path-level parameters section 2.1 copies into the operation level: its hit covers them and its text holds
them (.spec/p1-retrieval-build.md, Behaviour 3; ticket criteria 1 and 2). Only path-level parameters are
copied into the text; path-level servers, which the operation unit also inherits, are not (orchestrator ruling
R22g).

An operation segment is its operation unit, and the path-level values it carries are the values that unit
inherits under OpenAPI's override rule: an operation that redeclares a parameter with the same name and in
does not inherit the path-level one. Its hit covers the minimal set of pointers of the operation's own
subtree and of the inherited values' sources.

In the 3.0 Petstore of hand_documents.py, /pets/{petId} declares petId and X-Tenant at the path level; its get
inherits both, and its put redeclares petId and inherits only X-Tenant. The path item also holds delete, so
no operation segment covers the whole path item, and each parameter has several members, so a parameter
wholly inherited is named by its own pointer and both together by /parameters.

The criterion 1 checks over W-GURU itself are in test_w_guru_partitions.py.
"""

import pytest

from operation_parts import answering
from p1_retrieval.partitions import OperationPartition, project_hits

SHOW_PET = "petstore-3.0.json#/paths/~1pets~1{petId}/get"
REPLACE_PET = "petstore-3.0.json#/paths/~1pets~1{petId}/put"


# One path item with all eight methods beside every key a path item holds that is not an operation, and a
# second path item that declares no operation at all.
EVERY_METHOD = {
    "openapi": "3.0.3",
    "info": {"title": "Pets", "version": "1.0.0"},
    "paths": {
        "/pets": {
            "summary": "Pets",
            "description": "Every method on one path",
            "servers": [{"url": "https://pets.example.test"}],
            "parameters": [{"in": "header", "name": "X-Tenant", "schema": {"type": "string"}}],
            "x-owner": "pets-team",
            "get": answering("listPets"),
            "put": answering("replacePets"),
            "post": answering("createPet"),
            "delete": answering("deletePets"),
            "options": answering("describePets"),
            "head": answering("checkPets"),
            "patch": answering("updatePets"),
            "trace": answering("tracePets"),
        },
        "/health": {
            "summary": "A path item without operations",
            "parameters": [{"in": "query", "name": "verbose", "schema": {"type": "boolean"}}],
        },
    },
}


# A path item declaring servers and a parameter; neither operation declares servers of its own, so the
# adapter has both operations inherit the path-level servers as well as the parameter, and section 2.1
# copies only the parameter into the operation's text (orchestrator ruling R22g).
SERVED = {
    "openapi": "3.0.3",
    "info": {"title": "Pets", "version": "1.0.0"},
    "paths": {
        "/pets": {
            "servers": [{"url": "https://eu.pets.example.test/v1", "description": "EU region"}],
            "parameters": [{"in": "header", "name": "X-Region-Tenant", "schema": {"type": "string"}}],
            "get": answering("listPets"),
            "post": answering("createPet"),
        },
    },
}


def hits_by_units(graph, segments):
    """Each segment's hit, keyed by the segment's units."""
    return dict(zip([tuple(segment.units) for segment in segments], project_hits(graph, segments), strict=True))


def test_operation_partition_emits_one_segment_per_http_method_of_a_path_item(build_graph):
    graph = build_graph(EVERY_METHOD, "every-method.json")
    segments = OperationPartition().partition(graph)
    assert sorted(tuple(segment.units) for segment in segments) == [
        ("every-method.json#/paths/~1pets/delete",),
        ("every-method.json#/paths/~1pets/get",),
        ("every-method.json#/paths/~1pets/head",),
        ("every-method.json#/paths/~1pets/options",),
        ("every-method.json#/paths/~1pets/patch",),
        ("every-method.json#/paths/~1pets/post",),
        ("every-method.json#/paths/~1pets/put",),
        ("every-method.json#/paths/~1pets/trace",),
    ]


@pytest.mark.parametrize(
    ("document", "operations"),
    [
        pytest.param(
            "petstore_3",
            [
                ("petstore-3.0.json#/paths/~1pets/get",),
                ("petstore-3.0.json#/paths/~1pets/post",),
                ("petstore-3.0.json#/paths/~1pets~1{petId}/delete",),
                ("petstore-3.0.json#/paths/~1pets~1{petId}/get",),
                ("petstore-3.0.json#/paths/~1pets~1{petId}/put",),
            ],
            id="openapi-3-0",
        ),
        pytest.param(
            "swagger_2",
            [("petstore-2.0.json#/paths/~1pets/get",), ("petstore-2.0.json#/paths/~1pets/post",)],
            id="swagger-2-0",
        ),
        pytest.param(
            "unicode_3_1",
            [
                ("cafes.json#/paths/~1cafés~1{名前}/get",),
                ("cafes.json#/paths/~1cafés~1{名前}/patch",),
                ("cafes.json#/paths/~1~0user~1files~1{path}/put",),
            ],
            id="openapi-3-1-unicode-and-tilde-paths",
        ),
        pytest.param("no_paths", [], id="no-operations"),
    ],
)
def test_operation_partition_emits_one_segment_per_operation_of_the_document(
    document, operations, build_graph, hand_documents
):
    described = getattr(hand_documents, document)
    graph = build_graph(described.document, described.name)
    segments = OperationPartition().partition(graph)
    assert sorted(tuple(segment.units) for segment in segments) == sorted(operations)


def test_operation_segment_hit_covers_the_path_level_parameters_it_inherits(build_graph, hand_documents):
    petstore = hand_documents.petstore_3
    graph = build_graph(petstore.document, petstore.name)
    hits = hits_by_units(graph, OperationPartition().partition(graph))
    assert sorted(hits[(SHOW_PET,)].pointers) == [
        "/paths/~1pets~1{petId}/get",
        "/paths/~1pets~1{petId}/parameters",
    ]


def test_operation_segment_text_holds_the_path_level_parameter_values(build_graph, hand_documents):
    # Ruling T7: where the copied-in values sit inside the minified text is not given, only that the text
    # holds them. Each value below appears nowhere in the operation's own subtree.
    petstore = hand_documents.petstore_3
    graph = build_graph(petstore.document, petstore.name)
    text = hits_by_units(graph, OperationPartition().partition(graph))[(SHOW_PET,)].text
    assert [value in text for value in ("The pet to act on", "X-Tenant", "The tenant")] == [True, True, True]


def test_operation_segment_text_leaves_out_the_path_level_servers(build_graph):
    # R22g: path-level parameters are copied into the text, path-level servers are not. The parameter's name
    # is asserted beside the servers' url and description, so the row shows inherited values are copied in
    # this document while the servers are not.
    graph = build_graph(SERVED, "served.json")
    text = hits_by_units(graph, OperationPartition().partition(graph))[("served.json#/paths/~1pets/get",)].text
    assert [value in text for value in ("X-Region-Tenant", "https://eu.pets.example.test/v1", "EU region")] == [
        True,
        False,
        False,
    ]


def test_operation_redeclaring_a_path_level_parameter_covers_only_the_parameters_it_inherits(
    build_graph, hand_documents
):
    petstore = hand_documents.petstore_3
    graph = build_graph(petstore.document, petstore.name)
    hits = hits_by_units(graph, OperationPartition().partition(graph))
    assert sorted(hits[(REPLACE_PET,)].pointers) == [
        "/paths/~1pets~1{petId}/parameters/1",
        "/paths/~1pets~1{petId}/put",
    ]
