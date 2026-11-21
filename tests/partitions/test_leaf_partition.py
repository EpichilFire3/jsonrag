"""The leaf partition emits one segment per leaf of every unit, carrying its RFC 9535 Normalized Path; each
leaf segment's hit covers that leaf's pointer; and each leaf segment names its owning operation, or none when
the leaf lies outside every /paths/<path>/<method> subtree (.spec/p1-retrieval-build.md, Behaviour 3; ticket
criterion 7; orchestrator rulings R1, R22a and R22f).

A leaf is a scalar or an empty container a unit holds, the $ref strings that became edges included. Every
leaf of a document is held by exactly one unit; the path-level values an operation inherits are copies, not
leaves of their own, so a path-level parameter's leaves are one segment each, owned by no operation.

A leaf segment's hit text is its Normalized Path, ": ", and its value, a string written as itself (ruling
T2). The Normalized Path is $ then one bracketed step per token: a member name single-quoted, with ' and \\
escaped by a backslash, BS FF LF CR HT written \\b \\f \\n \\r \\t, the other control characters below U+0020
as \\u00xx in lower-case hex, and everything else (DEL, double quote, ~, /, non-ASCII) as itself; an array
index bare. The document tells an index from a member named by digits. How a value that is not a string is
written is not given, so those rows check the "<Normalized Path>: " prefix only (A3). Segment.leaf's own form
is not in the surface, so the path is read from the hit text (ruling T3).

Each hit is matched to its leaf by the one document leaf its pointers cover (conftest.py's leaf_of), which
holds whether a minimal set names a leaf that is the only member of its parent by the leaf or by the parent.
A leaf with a sibling has exactly one minimal set, the leaf's own pointer.
"""

from types import SimpleNamespace

import pytest

from p1_retrieval.partitions import LeafPartition, find_owners, project_hits

# Path-level parameter and summary beside two operations; one reference string.
PETS = SimpleNamespace(
    name="pets.json",
    document={
        "openapi": "3.0.3",
        "info": {"title": "Pets", "version": "1.0.0"},
        "paths": {
            "/pets": {
                "summary": "Every pet",
                "parameters": [{"in": "header", "name": "X-Tenant"}],
                "get": {
                    "operationId": "listPets",
                    "responses": {
                        "200": {
                            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Pet"}}},
                            "description": "Pets",
                        },
                    },
                },
                "post": {"operationId": "createPet", "responses": {"201": {"description": "Created"}}},
            },
        },
        "components": {"schemas": {"Pet": {"title": "Pet", "type": "object"}}},
    },
)
LIST_PETS = "pets.json#/paths/~1pets/get"
CREATE_PET = "pets.json#/paths/~1pets/post"
LIST_PETS_2 = "petstore-2.0.json#/paths/~1pets/get"
CREATE_PET_2 = "petstore-2.0.json#/paths/~1pets/post"


def leaf_hits(build_graph, described):
    """The leaf partition's segments of a document and their hits."""
    graph = build_graph(described.document, described.name)
    segments = LeafPartition().partition(graph)
    return graph, segments, project_hits(graph, segments)


@pytest.mark.parametrize(
    ("pick", "leaves"),
    [
        pytest.param(
            lambda documents: PETS,
            [
                "/openapi",
                "/info/title",
                "/info/version",
                "/paths/~1pets/summary",
                "/paths/~1pets/parameters/0/in",
                "/paths/~1pets/parameters/0/name",
                "/paths/~1pets/get/operationId",
                "/paths/~1pets/get/responses/200/content/application~1json/schema/$ref",
                "/paths/~1pets/get/responses/200/description",
                "/paths/~1pets/post/operationId",
                "/paths/~1pets/post/responses/201/description",
                "/components/schemas/Pet/title",
                "/components/schemas/Pet/type",
            ],
            id="openapi-3-0-with-path-level-values",
        ),
        pytest.param(
            lambda documents: documents.empty_and_null,
            [
                "/openapi",
                "/info/title",
                "/info/version",
                "/info/x-none",
                "/info/x-zero",
                "/info/x-empty",
                "/paths/~1flags/get/operationId",
                "/paths/~1flags/get/parameters",
                "/paths/~1flags/get/security/0",
                "/paths/~1flags/get/summary",
                "/paths/~1flags/head/operationId",
                "/paths/~1flags/head/responses",
                "/components/schemas/Empty/properties",
                "/components/schemas/Empty/type",
                "/components/schemas/Flag/default",
                "/components/schemas/Flag/nullable",
                "/components/schemas/Flag/type",
            ],
            id="empty-containers-null-false-zero-and-empty-string",
        ),
        pytest.param(
            lambda documents: documents.swagger_2,
            [
                "/swagger",
                "/info/title",
                "/info/version",
                "/paths/~1pets/get/operationId",
                "/paths/~1pets/get/responses/200/description",
                "/paths/~1pets/get/responses/200/schema/type",
                "/paths/~1pets/get/responses/200/schema/items/$ref",
                "/paths/~1pets/get/responses/404/$ref",
                "/paths/~1pets/post/operationId",
                "/paths/~1pets/post/parameters/0/in",
                "/paths/~1pets/post/parameters/0/name",
                "/paths/~1pets/post/parameters/0/schema/$ref",
                "/paths/~1pets/post/responses/201/description",
                "/definitions/Pet/type",
                "/definitions/Pet/properties/name/type",
                "/definitions/Error/type",
                "/definitions/Error/properties/message/type",
                "/parameters/Limit/in",
                "/parameters/Limit/name",
                "/parameters/Limit/type",
                "/responses/NotFound/description",
                "/responses/NotFound/schema/$ref",
            ],
            id="swagger-2-0",
        ),
    ],
)
def test_leaf_partition_emits_one_segment_per_leaf(pick, leaves, build_graph, hand_documents, leaf_of):
    described = pick(hand_documents)
    _, _, hits = leaf_hits(build_graph, described)
    assert sorted(leaf_of(described.document, hit) for hit in hits) == sorted(leaves)


def test_leaf_hit_text_is_its_normalized_path_and_value(build_graph, leaf_of):
    _, _, hits = leaf_hits(build_graph, PETS)
    assert {leaf_of(PETS.document, hit): hit.text for hit in hits} == {
        "/openapi": "$['openapi']: 3.0.3",
        "/info/title": "$['info']['title']: Pets",
        "/info/version": "$['info']['version']: 1.0.0",
        "/paths/~1pets/summary": "$['paths']['/pets']['summary']: Every pet",
        "/paths/~1pets/parameters/0/in": "$['paths']['/pets']['parameters'][0]['in']: header",
        "/paths/~1pets/parameters/0/name": "$['paths']['/pets']['parameters'][0]['name']: X-Tenant",
        "/paths/~1pets/get/operationId": "$['paths']['/pets']['get']['operationId']: listPets",
        "/paths/~1pets/get/responses/200/content/application~1json/schema/$ref": (
            "$['paths']['/pets']['get']['responses']['200']['content']['application/json']['schema']['$ref']: "
            "#/components/schemas/Pet"
        ),
        "/paths/~1pets/get/responses/200/description": "$['paths']['/pets']['get']['responses']['200']['description']: Pets",
        "/paths/~1pets/post/operationId": "$['paths']['/pets']['post']['operationId']: createPet",
        "/paths/~1pets/post/responses/201/description": (
            "$['paths']['/pets']['post']['responses']['201']['description']: Created"
        ),
        "/components/schemas/Pet/title": "$['components']['schemas']['Pet']['title']: Pet",
        "/components/schemas/Pet/type": "$['components']['schemas']['Pet']['type']: object",
    }


@pytest.mark.parametrize(
    ("pointer", "text"),
    [
        pytest.param("/info/", "$['info']['']: empty key", id="empty-member-name"),
        pytest.param("/info/x-it's", "$['info']['x-it\\'s']: apostrophe", id="apostrophe-escaped"),
        pytest.param("/info/x-back\\slash", "$['info']['x-back\\\\slash']: backslash", id="backslash-escaped"),
        pytest.param('/info/x-quote"d', "$['info']['x-quote\"d']: double quote", id="double-quote-as-itself"),
        pytest.param("/info/x-a~0b~1c", "$['info']['x-a~b/c']: tilde and slash", id="tilde-and-slash-as-themselves"),
        pytest.param("/info/x-line\nbreak", "$['info']['x-line\\nbreak']: line feed", id="line-feed-as-backslash-n"),
        pytest.param("/info/x-tab\there", "$['info']['x-tab\\there']: tab", id="tab-as-backslash-t"),
        pytest.param(
            "/info/x-carriage\rreturn",
            "$['info']['x-carriage\\rreturn']: carriage return",
            id="carriage-return-as-backslash-r",
        ),
        pytest.param("/info/x-form\ffeed", "$['info']['x-form\\ffeed']: form feed", id="form-feed-as-backslash-f"),
        pytest.param("/info/x-back\bspace", "$['info']['x-back\\bspace']: backspace", id="backspace-as-backslash-b"),
        pytest.param(
            "/info/x-vertical\x0btab",
            "$['info']['x-vertical\\u000btab']: vertical tab",
            id="vertical-tab-as-lower-case-u000b",
        ),
        pytest.param("/info/x-null\x00byte", "$['info']['x-null\\u0000byte']: null byte", id="null-byte-as-u0000"),
        pytest.param(
            "/info/x-unit\x1fseparator",
            "$['info']['x-unit\\u001fseparator']: unit separator",
            id="unit-separator-as-lower-case-u001f",
        ),
        pytest.param("/info/x-delete\x7f", "$['info']['x-delete\x7f']: delete", id="delete-as-itself"),
        pytest.param("/info/x-café 東京 ☕", "$['info']['x-café 東京 ☕']: non-ascii", id="non-ascii-as-itself"),
        pytest.param("/info/x-matrix/1/0", "$['info']['x-matrix'][1][0]: c", id="nested-array-indices-bare"),
        pytest.param(
            "/paths/~1pets~1{petId}/parameters/1/name",
            "$['paths']['/pets/{petId}']['parameters'][1]['name']: X-Tenant",
            id="array-index-bare",
        ),
        pytest.param(
            "/paths/~1pets~1{petId}/get/responses/200/description",
            "$['paths']['/pets/{petId}']['get']['responses']['200']['description']: The pet",
            id="member-named-by-digits-quoted",
        ),
        pytest.param(
            "/components/schemas/Pet/properties/0/type",
            "$['components']['schemas']['Pet']['properties']['0']['type']: string",
            id="member-named-zero-quoted",
        ),
        pytest.param(
            "/paths/~1pets~1{petId}/get/responses/200/content/application~1json/schema/$ref",
            "$['paths']['/pets/{petId}']['get']['responses']['200']['content']['application/json']['schema']['$ref']: "
            "#/components/schemas/Pet",
            id="reference-string",
        ),
    ],
)
def test_leaf_hit_text_writes_the_key_as_an_rfc_9535_normalized_path(
    pointer, text, build_graph, hand_documents, leaf_of
):
    escapes = hand_documents.escapes
    _, _, hits = leaf_hits(build_graph, escapes)
    assert {leaf_of(escapes.document, hit): hit.text for hit in hits}.get(pointer) == text


@pytest.mark.parametrize(
    ("pointer", "prefix"),
    [
        pytest.param("/info/x-none", "$['info']['x-none']: ", id="null"),
        pytest.param("/info/x-zero", "$['info']['x-zero']: ", id="zero"),
        pytest.param("/info/x-empty", "$['info']['x-empty']: ", id="empty-object"),
        pytest.param(
            "/components/schemas/Flag/default", "$['components']['schemas']['Flag']['default']: ", id="false"
        ),
        pytest.param("/paths/~1flags/get/parameters", "$['paths']['/flags']['get']['parameters']: ", id="empty-array"),
        pytest.param(
            "/paths/~1flags/get/security/0",
            "$['paths']['/flags']['get']['security'][0]: ",
            id="empty-object-inside-an-array",
        ),
        pytest.param("/paths/~1flags/get/summary", "$['paths']['/flags']['get']['summary']: ", id="empty-string"),
    ],
)
def test_leaf_hit_text_of_an_empty_null_false_or_zero_value_starts_with_its_normalized_path(
    pointer, prefix, build_graph, hand_documents, leaf_of
):
    flags = hand_documents.empty_and_null
    _, _, hits = leaf_hits(build_graph, flags)
    text = {leaf_of(flags.document, hit): hit.text for hit in hits}.get(pointer, "")
    assert text[: len(prefix)] == prefix


@pytest.mark.parametrize(
    "pointer",
    [
        pytest.param("/openapi", id="top-level-member"),
        pytest.param("/info/title", id="spec-card-member"),
        pytest.param("/paths/~1pets/summary", id="path-item-member"),
        pytest.param("/paths/~1pets/parameters/0/name", id="path-level-parameter-member"),
        pytest.param("/paths/~1pets/get/operationId", id="operation-member"),
        pytest.param("/paths/~1pets/get/responses/200/description", id="member-deep-in-an-operation"),
        pytest.param("/components/schemas/Pet/type", id="component-schema-member"),
    ],
)
def test_leaf_hit_covers_exactly_its_own_pointer(pointer, build_graph, leaf_of):
    _, _, hits = leaf_hits(build_graph, PETS)
    covered = {leaf_of(PETS.document, hit): list(hit.pointers) for hit in hits}
    assert covered.get(pointer) == [pointer]


@pytest.mark.parametrize(
    ("pick", "owners"),
    [
        pytest.param(
            lambda documents: PETS,
            {
                "/openapi": None,
                "/info/title": None,
                "/info/version": None,
                "/paths/~1pets/summary": None,
                "/paths/~1pets/parameters/0/in": None,
                "/paths/~1pets/parameters/0/name": None,
                "/paths/~1pets/get/operationId": LIST_PETS,
                "/paths/~1pets/get/responses/200/content/application~1json/schema/$ref": LIST_PETS,
                "/paths/~1pets/get/responses/200/description": LIST_PETS,
                "/paths/~1pets/post/operationId": CREATE_PET,
                "/paths/~1pets/post/responses/201/description": CREATE_PET,
                "/components/schemas/Pet/title": None,
                "/components/schemas/Pet/type": None,
            },
            id="openapi-3-0-with-path-level-values",
        ),
        pytest.param(
            lambda documents: documents.swagger_2,
            {
                "/swagger": None,
                "/info/title": None,
                "/info/version": None,
                "/paths/~1pets/get/operationId": LIST_PETS_2,
                "/paths/~1pets/get/responses/200/description": LIST_PETS_2,
                "/paths/~1pets/get/responses/200/schema/type": LIST_PETS_2,
                "/paths/~1pets/get/responses/200/schema/items/$ref": LIST_PETS_2,
                "/paths/~1pets/get/responses/404/$ref": LIST_PETS_2,
                "/paths/~1pets/post/operationId": CREATE_PET_2,
                "/paths/~1pets/post/parameters/0/in": CREATE_PET_2,
                "/paths/~1pets/post/parameters/0/name": CREATE_PET_2,
                "/paths/~1pets/post/parameters/0/schema/$ref": CREATE_PET_2,
                "/paths/~1pets/post/responses/201/description": CREATE_PET_2,
                "/definitions/Pet/type": None,
                "/definitions/Pet/properties/name/type": None,
                "/definitions/Error/type": None,
                "/definitions/Error/properties/message/type": None,
                "/parameters/Limit/in": None,
                "/parameters/Limit/name": None,
                "/parameters/Limit/type": None,
                "/responses/NotFound/description": None,
                "/responses/NotFound/schema/$ref": None,
            },
            id="swagger-2-0",
        ),
    ],
)
def test_leaf_segment_names_its_owning_operation_or_none(pick, owners, build_graph, hand_documents, leaf_of):
    described = pick(hand_documents)
    graph, segments, hits = leaf_hits(build_graph, described)
    named = find_owners(graph, segments)
    assert {leaf_of(described.document, hit): owner for hit, owner in zip(hits, named, strict=True)} == owners
