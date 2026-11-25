"""The filter applies the extracted filter first, to compute the candidate set the retriever ranks: a
segment or chunk stays when any operation its covered pointers attribute to passes the filter, and one
that attributes to no operation is never excluded (.spec/p1-retrieval-build.md, Behaviour 7; orchestrator
ruling R2; ticket criteria 1, 2, 4, 5 and 6). Selection.candidates are hit indices; the spec states no
order for them, so they are compared sorted.

The segment and window scopes are laid out in conftest.py. In every case below some candidate that
attributes to an operation passes, so no query reruns and the candidate set is the filtered one.

Criterion 4 reads "operations whose path contains it": a fragment from the middle or the end of a path
selects that path's operations, matched at whole path segments (R11c). Terms of different kinds in one
query form one filter a candidate must meet whole (p1_retrieval.constraints.admits: "meets every
constraint").
"""

import pytest
from pairing import paired

DELETE_QUERY = "which operations answer a DELETE request"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("which operations answer a GET request", [0, 2, 4, 6, 7, 8], id="get"),
        pytest.param("which operations answer a POST request", [1, 5, 6, 7, 8], id="post"),
        pytest.param(DELETE_QUERY, [3, 6, 7, 8], id="delete"),
        pytest.param("which operations answer a get request", [0, 2, 4, 6, 7, 8], id="method-word-in-lower-case"),
        pytest.param("GET and again GET", [0, 2, 4, 6, 7, 8], id="method-word-named-twice"),
    ],
)
def test_method_word_leaves_only_segments_of_operations_with_that_method(segment_filter, query, expected):
    assert sorted(segment_filter.select(query).candidates) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("anything about pets", [0, 1, 2, 3, 6, 7, 8], id="tag-of-four-operations"),
        pytest.param("anything about the store", [4, 5, 6, 7, 8], id="tag-of-two-operations"),
    ],
)
def test_tag_leaves_only_segments_of_operations_carrying_that_tag(segment_filter, query, expected):
    assert sorted(segment_filter.select(query).candidates) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("which ones are sold", [0, 6, 7, 8], id="enum-of-an-operation-parameter"),
        pytest.param("which ones are approved", [4, 6, 7, 8], id="enum-of-another-operation"),
        pytest.param("orders for the emea region", [4, 5, 6, 7, 8], id="enum-of-an-inherited-path-level-parameter"),
    ],
)
def test_enum_value_leaves_only_segments_of_operations_holding_it(segment_filter, query, expected):
    assert sorted(segment_filter.select(query).candidates) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("what lives under /store/orders", [4, 5, 6, 7, 8], id="whole-path"),
        pytest.param("what lives under /pets", [0, 1, 2, 3, 6, 7, 8], id="first-segment-of-two-paths"),
        pytest.param("what lives under /orders", [4, 5, 6, 7, 8], id="last-segment-of-a-path"),
        pytest.param("what lives under /pets/{petId}", [2, 3, 6, 7, 8], id="templated-path"),
        pytest.param("what lives under /store/orders?", [4, 5, 6, 7, 8], id="path-before-a-question-mark"),
        pytest.param('what lives under "/pets/{petId}"', [2, 3, 6, 7, 8], id="quoted-path"),
        pytest.param("what lives under store/orders", [4, 5, 6, 7, 8], id="path-without-its-leading-slash"),
    ],
)
def test_path_fragment_leaves_only_segments_of_operations_whose_path_contains_it(segment_filter, query, expected):
    assert sorted(segment_filter.select(query).candidates) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("which GET operations are about the store", [4, 6, 7, 8], id="method-and-tag"),
        pytest.param("add a POST under /pets", [1, 6, 7, 8], id="method-and-path"),
    ],
)
def test_terms_of_different_kinds_leave_only_segments_of_operations_meeting_every_one(segment_filter, query, expected):
    assert sorted(segment_filter.select(query).candidates) == expected


@pytest.mark.parametrize(
    ("query", "straddling"),
    [
        pytest.param("which operations answer a POST request", 1, id="method-passes-the-second-of-two-operations"),
        pytest.param("which operations answer a POST request", 2, id="method-passes-the-first-of-two-path-items"),
        pytest.param("anything about the store", 4, id="tag-passes-one-of-two-operations"),
        pytest.param("which ones are sold", 1, id="enum-passes-one-of-two-operations"),
        pytest.param("what lives under /pets/{petId}", 2, id="path-passes-one-of-two-operations"),
    ],
)
def test_window_chunk_attributing_to_a_passing_and_a_failing_operation_stays_a_candidate(
    window_filter, query, straddling
):
    assert straddling in window_filter.select(query).candidates


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param(
            "which operations answer a POST request",
            [1, 2, 5, 6],
            id="post-excludes-the-get-window-and-the-get-and-delete-window",
        ),
        pytest.param(DELETE_QUERY, [3, 4, 6], id="delete-excludes-windows-of-get-and-post-only"),
        pytest.param("anything about the store", [4, 5, 6], id="store-excludes-windows-of-pets-operations-only"),
        pytest.param("which ones are sold", [0, 1, 6], id="sold-excludes-windows-without-get-pets"),
    ],
)
def test_window_chunk_attributing_only_to_failing_operations_is_excluded(window_filter, query, expected):
    assert sorted(window_filter.select(query).candidates) == expected


@pytest.mark.parametrize(
    ("unattributed", "query"),
    paired(
        [
            pytest.param(6, id="component-schema-segment"),
            pytest.param(7, id="leaf-of-a-path-item-parameter"),
            pytest.param(8, id="leaf-of-info"),
        ],
        [
            pytest.param(DELETE_QUERY, id="method"),
            pytest.param("anything about the store", id="tag"),
            pytest.param("which ones are sold", id="enum"),
            pytest.param("what lives under /pets/{petId}", id="path"),
        ],
    ),
)
def test_segment_attributing_to_no_operation_stays_a_candidate(segment_filter, query, unattributed):
    assert unattributed in segment_filter.select(query).candidates


def test_scope_whose_hits_all_attribute_to_no_operation_keeps_every_hit(pets_filter):
    rule_filter = pets_filter(
        [
            ("/components/schemas/Pet",),
            ("/paths/~1pets~1{petId}/parameters/0/name",),
            ("/info/title",),
        ]
    )
    assert sorted(rule_filter.select(DELETE_QUERY).candidates) == [0, 1, 2]


def test_scope_without_hits_has_no_candidate(pets_filter):
    assert list(pets_filter([]).select(DELETE_QUERY).candidates) == []


def test_hit_listed_twice_is_judged_alike(pets_filter):
    rule_filter = pets_filter([("/paths/~1pets/get",), ("/paths/~1pets/get",), ("/paths/~1pets/post",)])
    assert sorted(rule_filter.select("which operations answer a GET request").candidates) == [0, 1]


# A Swagger 2.0 document: its enum sits on the parameter itself, not under a schema. Hits: 0 GET /animals
# (tag animals, enum kind: feline, canine), 1 POST /animals (tag intake), 2 the Animal definition.
SHELTER = "shelter.json"
SHELTER_DOCUMENT = {
    "swagger": "2.0",
    "info": {"title": "Shelter", "version": "1.0.0"},
    "paths": {
        "/animals": {
            "get": {
                "operationId": "listAnimals",
                "tags": ["animals"],
                "parameters": [{"name": "kind", "in": "query", "type": "string", "enum": ["feline", "canine"]}],
                "responses": {"200": {"description": "The animals"}},
            },
            "post": {
                "operationId": "admitAnimal",
                "tags": ["intake"],
                "parameters": [{"name": "animal", "in": "body", "schema": {"$ref": "#/definitions/Animal"}}],
                "responses": {"201": {"description": "Admitted"}},
            },
        },
    },
    "definitions": {"Animal": {"type": "object", "properties": {"name": {"type": "string"}}}},
}
SHELTER_HITS = [
    (SHELTER, ("/paths/~1animals/get",)),
    (SHELTER, ("/paths/~1animals/post",)),
    (SHELTER, ("/definitions/Animal",)),
]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("which operations answer a GET request", [0, 2], id="method"),
        pytest.param("anything about intake", [1, 2], id="tag"),
        pytest.param("which ones are feline", [0, 2], id="enum-on-the-parameter"),
    ],
)
def test_swagger_2_document_is_filtered_like_an_openapi_3_document(build_filter, query, expected):
    rule_filter = build_filter({SHELTER: SHELTER_DOCUMENT}, SHELTER_HITS)
    assert sorted(rule_filter.select(query).candidates) == expected


# Two documents in one scope, each with GET /pets, carrying different tags. The scorer identifies an
# operation by its document as well as its method and path, so hit 0 attributes only to the cats
# operation and hit 1 only to the dogs one.
CATS = "cats.json"
DOGS = "dogs.json"
CATS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Cats", "version": "1.0.0"},
    "paths": {
        "/pets": {"get": {"operationId": "listCats", "tags": ["cats"], "responses": {"200": {"description": "Cats"}}}}
    },
}
DOGS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Dogs", "version": "1.0.0"},
    "paths": {
        "/pets": {"get": {"operationId": "listDogs", "tags": ["dogs"], "responses": {"200": {"description": "Dogs"}}}}
    },
}
TWO_DOCUMENT_HITS = [(CATS, ("/paths/~1pets/get",)), (DOGS, ("/paths/~1pets/get",))]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("anything about dogs", [1], id="tag-of-the-second-document"),
        pytest.param("anything about cats", [0], id="tag-of-the-first-document"),
    ],
)
def test_operation_is_told_apart_by_its_document(build_filter, query, expected):
    rule_filter = build_filter({CATS: CATS_DOCUMENT, DOGS: DOGS_DOCUMENT}, TWO_DOCUMENT_HITS)
    assert sorted(rule_filter.select(query).candidates) == expected
