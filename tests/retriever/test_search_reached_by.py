"""A hit outside every operation names the operations that reach it, and no other, whatever the references pass through
(core-promotion spec, requirement 21).

In DEPOT each of two operations has a shared request body of its own, and each body refers to a schema of its own. The
path /crates/{id} gives both its operations one shared parameter, which refers to a third schema.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever

DONE = {"200": {"description": "Done"}}


def reference(section, name):
    return {"$ref": f"#/components/{section}/{name}"}


def body(schema):
    return {"content": {"application/json": {"schema": schema}}}


DEPOT = {
    "openapi": "3.0.3",
    "info": {"title": "Depot", "version": "1.0.0"},
    "paths": {
        "/pets": {
            "post": {"operationId": "addPet", "requestBody": reference("requestBodies", "Pet"), "responses": DONE}
        },
        "/users": {
            "post": {
                "operationId": "addUsers",
                "requestBody": reference("requestBodies", "UserArray"),
                "responses": DONE,
            }
        },
        "/crates/{id}": {
            "parameters": [reference("parameters", "Id")],
            "get": {"operationId": "readCrate", "responses": DONE},
            "delete": {"operationId": "dropCrate", "responses": DONE},
        },
    },
    "components": {
        "requestBodies": {
            "Pet": body(reference("schemas", "Pet")),
            "UserArray": body({"type": "array", "items": reference("schemas", "User")}),
        },
        "parameters": {
            "Id": {
                "name": "id",
                "in": "path",
                "required": True,
                "description": "Printed on the lid",
                "schema": reference("schemas", "Code"),
            }
        },
        "schemas": {
            "Pet": {"properties": {"breed": {"type": "string"}}},
            "User": {"properties": {"surname": {"type": "string"}}},
            "Code": {"type": "string", "description": "Twelve characters"},
        },
    },
}

ADD_PET = "/paths/~1pets/post"
ADD_USERS = "/paths/~1users/post"
DROP_CRATE = "/paths/~1crates~1{id}/delete"
READ_CRATE = "/paths/~1crates~1{id}/get"


@pytest.fixture(scope="module")
def depot():
    return OpenAPI30Retriever(json.dumps(DEPOT))


def list_reached_by(hits):
    """The unit of each hit and the operations that reach it."""
    return [(hit.pointer, sorted(hit.reached_by)) for hit in hits]


@pytest.mark.parametrize(
    ("keyword", "pointer", "operation"),
    [
        pytest.param("breed", "/components/schemas/Pet", ADD_PET, id="body-that-is-the-schema"),
        pytest.param("surname", "/components/schemas/User", ADD_USERS, id="body-that-is-an-array-of-it"),
    ],
)
def test_schema_behind_a_shared_request_body_names_only_its_operation(depot, keyword, pointer, operation):
    assert list_reached_by(depot.search(keyword)) == [(pointer, [operation])]


@pytest.mark.parametrize(
    ("keyword", "pointer"),
    [
        pytest.param("lid", "/components/parameters/Id", id="parameter"),
        pytest.param("twelve", "/components/schemas/Code", id="schema-of-the-parameter"),
    ],
)
def test_shared_parameter_of_a_path_names_every_operation_of_the_path(depot, keyword, pointer):
    assert list_reached_by(depot.search(keyword)) == [(pointer, [DROP_CRATE, READ_CRATE])]
