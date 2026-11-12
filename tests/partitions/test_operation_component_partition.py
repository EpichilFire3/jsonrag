"""The operation+component partition emits the operation segments plus one segment per component schema
(3.x components/schemas, 2.0 definitions; reusable parameters and responses get none), and each component
schema is linked to the operations that reference it by the unit graph's typed reference edges
(.spec/p1-retrieval-build.md, Behaviour 3; ticket criterion 3; orchestrator rulings R3, R22b and R22c).

An operation references a component schema when its content reaches it through reference edges, directly
or through other referenced content: an operation's content is its subtree and the path-level values it
inherits; a referenced node leads on to the references under it; and a reference reaches the component
schema it names or lies in. Only operations are referrers: a component that only another component
references has none. A `$ref` inside an x- extension is an opaque value, not a typed edge, so it links
nothing. Each case below is its own small document, named refs.json.

Referrers are compared as sorted lists per component (ruling T9); their order is observed through expansion
in test_component_expansion.py. Component segments attribute to no operation (orchestrator ruling R2).
"""

import pytest

from p1_retrieval.partitions import OperationComponentPartition, find_owners, find_referrers

INFO = {"title": "References", "version": "1.0.0"}
PET = "#/components/schemas/Pet"
NODE = "#/components/schemas/Node"
OBJECT = {"type": "object", "properties": {"name": {"type": "string"}}}
OWNER_KEY = {"type": "string", "format": "uuid"}


def answering(operation_id):
    return {"operationId": operation_id, "responses": {"200": {"description": "OK"}}}


def returning(reference, operation_id):
    """An operation whose one response's JSON schema is the given reference."""
    return {
        "operationId": operation_id,
        "responses": {"200": {"description": "OK", "content": {"application/json": {"schema": {"$ref": reference}}}}},
    }


def openapi(paths, **components):
    return {"openapi": "3.0.3", "info": INFO, "paths": paths, "components": components}


NO_COMPONENTS = {
    "openapi": "3.0.3",
    "info": INFO,
    "paths": {"/pets": {"get": answering("listPets"), "post": answering("createPet")}},
}

CYCLE = openapi(
    {"/nodes": {"get": returning(NODE, "listNodes")}},
    schemas={
        "Node": {"type": "object", "properties": {"link": {"$ref": "#/components/schemas/Link"}}},
        "Link": {"type": "object", "properties": {"node": {"$ref": NODE}}},
    },
)

PETSTORE_OPERATIONS = [
    ("petstore-3.0.json#/paths/~1pets/get",),
    ("petstore-3.0.json#/paths/~1pets/post",),
    ("petstore-3.0.json#/paths/~1pets~1{petId}/delete",),
    ("petstore-3.0.json#/paths/~1pets~1{petId}/get",),
    ("petstore-3.0.json#/paths/~1pets~1{petId}/put",),
]


@pytest.mark.parametrize(
    ("document", "segments"),
    [
        pytest.param(
            "petstore_3",
            [
                *PETSTORE_OPERATIONS,
                ("petstore-3.0.json#/components/schemas/Pet",),
                ("petstore-3.0.json#/components/schemas/Problem",),
            ],
            id="openapi-3-0-schemas-beside-reusable-parameters-and-responses",
        ),
        pytest.param(
            "swagger_2",
            [
                ("petstore-2.0.json#/paths/~1pets/get",),
                ("petstore-2.0.json#/paths/~1pets/post",),
                ("petstore-2.0.json#/definitions/Pet",),
                ("petstore-2.0.json#/definitions/Error",),
            ],
            id="swagger-2-0-definitions",
        ),
        pytest.param(
            "unicode_3_1",
            [
                ("cafes.json#/paths/~1cafés~1{名前}/get",),
                ("cafes.json#/paths/~1cafés~1{名前}/patch",),
                ("cafes.json#/paths/~1~0user~1files~1{path}/put",),
                ("cafes.json#/components/schemas/Café",),
            ],
            id="openapi-3-1",
        ),
        pytest.param(
            "no_paths",
            [("schemas-only.json#/components/schemas/Pet",), ("schemas-only.json#/components/schemas/Tag",)],
            id="no-operations",
        ),
    ],
)
def test_operation_component_partition_emits_the_operation_segments_and_one_segment_per_component_schema(
    document, segments, build_graph, hand_documents
):
    described = getattr(hand_documents, document)
    graph = build_graph(described.document, described.name)
    emitted = OperationComponentPartition().partition(graph)
    assert sorted(tuple(segment.units) for segment in emitted) == sorted(segments)


def test_operation_component_partition_of_a_document_without_components_is_its_operation_segments(build_graph):
    graph = build_graph(NO_COMPONENTS, "no-components.json")
    emitted = OperationComponentPartition().partition(graph)
    assert sorted(tuple(segment.units) for segment in emitted) == [
        ("no-components.json#/paths/~1pets/get",),
        ("no-components.json#/paths/~1pets/post",),
    ]


@pytest.mark.parametrize(
    ("document", "linked"),
    [
        pytest.param(
            "petstore_3",
            {
                "petstore-3.0.json#/components/schemas/Pet": sorted(
                    [
                        "petstore-3.0.json#/paths/~1pets/get",
                        "petstore-3.0.json#/paths/~1pets/post",
                        "petstore-3.0.json#/paths/~1pets~1{petId}/get",
                    ]
                ),
                "petstore-3.0.json#/components/schemas/Problem": ["petstore-3.0.json#/paths/~1pets/post"],
            },
            id="openapi-3-0",
        ),
        pytest.param(
            "swagger_2",
            {
                "petstore-2.0.json#/definitions/Pet": [
                    "petstore-2.0.json#/paths/~1pets/get",
                    "petstore-2.0.json#/paths/~1pets/post",
                ],
                "petstore-2.0.json#/definitions/Error": ["petstore-2.0.json#/paths/~1pets/get"],
            },
            id="swagger-2-0",
        ),
    ],
)
def test_component_schemas_are_linked_to_the_operations_that_reference_them(
    document, linked, build_graph, hand_documents
):
    described = getattr(hand_documents, document)
    referrers = find_referrers(build_graph(described.document, described.name))
    assert {component: sorted(operations) for component, operations in referrers.items()} == linked


@pytest.mark.parametrize(
    ("document", "component", "operations"),
    [
        pytest.param(
            openapi({"/pets": {"get": returning(PET, "listPets")}}, schemas={"Pet": OBJECT, "Tag": {"type": "string"}}),
            "/components/schemas/Pet",
            ["/paths/~1pets/get"],
            id="direct-reference",
        ),
        pytest.param(
            openapi(
                {"/names": {"get": returning("#/components/schemas/Pet/properties/name", "listNames")}},
                schemas={"Pet": OBJECT},
            ),
            "/components/schemas/Pet",
            ["/paths/~1names/get"],
            id="reference-to-a-node-inside-the-component",
        ),
        pytest.param(
            openapi(
                {"/envelopes": {"get": returning("#/components/schemas/Envelope", "listEnvelopes")}},
                schemas={
                    "Envelope": {"type": "object", "properties": {"wrapper": {"$ref": "#/components/schemas/Wrapper"}}},
                    "Wrapper": {"type": "object", "properties": {"pet": {"$ref": PET}}},
                    "Pet": OBJECT,
                },
            ),
            "/components/schemas/Pet",
            ["/paths/~1envelopes/get"],
            id="through-two-other-components",
        ),
        pytest.param(
            openapi(
                {
                    "/pets": {
                        "get": {
                            "operationId": "listPets",
                            "parameters": [{"$ref": "#/components/parameters/Limit"}],
                            "responses": {"200": {"description": "OK"}},
                        },
                    },
                },
                parameters={"Limit": {"name": "limit", "in": "query", "schema": {"$ref": "#/components/schemas/Count"}}},
                schemas={"Count": {"type": "integer", "minimum": 1}},
            ),
            "/components/schemas/Count",
            ["/paths/~1pets/get"],
            id="through-a-reusable-parameter",
        ),
        pytest.param(
            openapi(
                {
                    "/pets": {
                        "get": {
                            "operationId": "listPets",
                            "responses": {
                                "200": {"description": "OK"},
                                "404": {"$ref": "#/components/responses/NotFound"},
                            },
                        },
                    },
                },
                responses={
                    "NotFound": {
                        "description": "Not found",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}},
                    },
                },
                schemas={"Error": OBJECT},
            ),
            "/components/schemas/Error",
            ["/paths/~1pets/get"],
            id="through-a-reusable-response",
        ),
        pytest.param(
            openapi(
                {
                    "/owners/{ownerId}": {
                        "parameters": [{"$ref": "#/components/parameters/OwnerId"}],
                        "get": answering("showOwner"),
                        "delete": answering("deleteOwner"),
                    },
                    "/health": {"get": answering("checkHealth")},
                },
                parameters={
                    "OwnerId": {
                        "name": "ownerId",
                        "in": "path",
                        "required": True,
                        "schema": {"$ref": "#/components/schemas/OwnerKey"},
                    },
                },
                schemas={"OwnerKey": OWNER_KEY},
            ),
            "/components/schemas/OwnerKey",
            ["/paths/~1owners~1{ownerId}/delete", "/paths/~1owners~1{ownerId}/get"],
            id="through-an-inherited-path-level-parameter-reference",
        ),
        pytest.param(
            openapi(
                {
                    "/owners/{ownerId}": {
                        "parameters": [
                            {
                                "name": "ownerId",
                                "in": "path",
                                "required": True,
                                "schema": {"$ref": "#/components/schemas/OwnerKey"},
                            },
                        ],
                        "get": answering("showOwner"),
                        "delete": answering("deleteOwner"),
                    },
                    "/health": {"get": answering("checkHealth")},
                },
                schemas={"OwnerKey": OWNER_KEY},
            ),
            "/components/schemas/OwnerKey",
            ["/paths/~1owners~1{ownerId}/delete", "/paths/~1owners~1{ownerId}/get"],
            id="through-an-inherited-inline-path-level-parameter-schema",
        ),
        pytest.param(CYCLE, "/components/schemas/Node", ["/paths/~1nodes/get"], id="cycle-entered-at-this-component"),
        pytest.param(CYCLE, "/components/schemas/Link", ["/paths/~1nodes/get"], id="cycle-entered-at-the-other-component"),
        pytest.param(
            openapi(
                {"/nodes": {"get": returning(NODE, "listNodes")}},
                schemas={"Node": {"type": "object", "properties": {"next": {"$ref": NODE}}}},
            ),
            "/components/schemas/Node",
            ["/paths/~1nodes/get"],
            id="self-referencing-component",
        ),
        pytest.param(
            openapi(
                {
                    "/pets": {
                        "get": {
                            "operationId": "listPets",
                            "x-sample": {"$ref": PET},
                            "responses": {"200": {"description": "OK"}},
                        },
                    },
                },
                schemas={"Pet": OBJECT},
            ),
            "/components/schemas/Pet",
            [],
            id="reference-inside-an-x-extension-links-nothing",
        ),
        pytest.param(
            openapi(
                {"/pets": {"get": answering("listPets")}},
                schemas={"Wrapper": {"type": "object", "properties": {"pet": {"$ref": PET}}}, "Pet": OBJECT},
            ),
            "/components/schemas/Pet",
            [],
            id="referenced-only-by-another-component",
        ),
        pytest.param(
            openapi(
                {
                    "/pets": {
                        "post": {
                            "operationId": "createPet",
                            "requestBody": {"content": {"application/json": {"schema": {"$ref": PET}}}},
                            "responses": {
                                "201": {
                                    "description": "Created",
                                    "content": {"application/json": {"schema": {"$ref": PET}}},
                                },
                            },
                        },
                    },
                },
                schemas={"Pet": OBJECT},
            ),
            "/components/schemas/Pet",
            ["/paths/~1pets/post"],
            id="referenced-twice-by-one-operation",
        ),
        pytest.param(
            openapi(
                {
                    "/pets": {
                        "get": returning(PET, "listPets"),
                        "post": returning("#/components/schemas/Missing", "createPet"),
                        "put": returning("https://schemas.example.test/pet.json#/Pet", "replacePet"),
                    },
                },
                schemas={"Pet": OBJECT},
            ),
            "/components/schemas/Pet",
            ["/paths/~1pets/get"],
            id="dangling-and-remote-references-beside-a-resolved-one",
        ),
        pytest.param(
            openapi({"/pets": {"get": returning(PET, "listPets")}}, schemas={"Pet": OBJECT, "Orphan": {"type": "string"}}),
            "/components/schemas/Orphan",
            [],
            id="component-no-one-references",
        ),
        pytest.param(
            {
                "swagger": "2.0",
                "info": INFO,
                "paths": {
                    "/pets": {
                        "post": {
                            "operationId": "createPet",
                            "parameters": [{"in": "body", "name": "pet", "schema": {"$ref": "#/definitions/Pet"}}],
                            "responses": {"201": {"description": "Created"}},
                        },
                    },
                },
                "definitions": {"Pet": OBJECT},
            },
            "/definitions/Pet",
            ["/paths/~1pets/post"],
            id="swagger-2-0-definition-referenced-directly",
        ),
        pytest.param(
            {
                "swagger": "2.0",
                "info": INFO,
                "paths": {
                    "/pets": {
                        "get": {
                            "operationId": "listPets",
                            "responses": {"200": {"description": "OK"}, "404": {"$ref": "#/responses/NotFound"}},
                        },
                    },
                },
                "definitions": {"Error": OBJECT},
                "responses": {"NotFound": {"description": "Not found", "schema": {"$ref": "#/definitions/Error"}}},
            },
            "/definitions/Error",
            ["/paths/~1pets/get"],
            id="swagger-2-0-definition-through-a-reusable-response",
        ),
    ],
)
def test_component_schema_is_referenced_by_the_operations_whose_content_reaches_it(
    document, component, operations, build_graph
):
    referrers = find_referrers(build_graph(document, "refs.json"))
    assert sorted(referrers.get(f"refs.json#{component}", ())) == sorted(f"refs.json#{op}" for op in operations)


def test_only_operation_segments_name_an_owning_operation(build_graph, hand_documents):
    petstore = hand_documents.petstore_3
    graph = build_graph(petstore.document, petstore.name)
    segments = OperationComponentPartition().partition(graph)
    owners = find_owners(graph, segments)
    assert dict(zip([tuple(segment.units) for segment in segments], owners, strict=True)) == {
        ("petstore-3.0.json#/paths/~1pets/get",): "petstore-3.0.json#/paths/~1pets/get",
        ("petstore-3.0.json#/paths/~1pets/post",): "petstore-3.0.json#/paths/~1pets/post",
        ("petstore-3.0.json#/paths/~1pets~1{petId}/delete",): "petstore-3.0.json#/paths/~1pets~1{petId}/delete",
        ("petstore-3.0.json#/paths/~1pets~1{petId}/get",): "petstore-3.0.json#/paths/~1pets~1{petId}/get",
        ("petstore-3.0.json#/paths/~1pets~1{petId}/put",): "petstore-3.0.json#/paths/~1pets~1{petId}/put",
        ("petstore-3.0.json#/components/schemas/Pet",): None,
        ("petstore-3.0.json#/components/schemas/Problem",): None,
    }
