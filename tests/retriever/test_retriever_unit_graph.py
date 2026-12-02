"""The unit graph a retriever builds through its adapter (core-promotion spec, requirements 6 and 37).

Every unit is identified by its pointer into the document as its author wrote it: its id is <document>#<pointer>.
"""

import json

import pytest

from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from jsonrag.validation import CoercionDiagnostic

MISSING = {"$ref": "#/components/schemas/Missing"}
MISSING_SITE = "/paths/~1pets/get/responses/200/content/application~1json/schema"
MISSING_RESPONSE = {"200": {"description": "Every pet.", "content": {"application/json": {"schema": MISSING}}}}


def list_units(retriever, kind=None):
    """The pointer of every unit, or of every unit of one type, sorted."""
    return sorted(unit.id.partition("#")[2] for unit in retriever.graph.units if kind in (None, unit.type))


def test_diagnostics_hold_the_graphs_own_beside_the_coercions(change_document, list_coercions):
    changes = {("paths", "/pets", "get", "cache"): 60, ("paths", "/pets", "get", "responses"): MISSING_RESPONSE}
    retriever = OpenAPI30Retriever(json.dumps(change_document("3.0", changes)))
    own = [entry.pointer for entry in retriever.diagnostics if not isinstance(entry, CoercionDiagnostic)]
    # The spec does not say whether the pointer is the reference object's or its $ref key's.
    assert (list_coercions(retriever), [pointer.removesuffix("/$ref") for pointer in own]) == (
        [("/paths/~1pets/get/cache", 60, "omitted")],
        [MISSING_SITE],
    )


def test_extension_under_paths_is_no_unit(change_document):
    internal = {"get": {"responses": {"200": {"description": "Internal."}}}}
    retriever = OpenAPI30Retriever(json.dumps(change_document("3.0", {("paths", "x-internal"): internal})))
    extension_units = [pointer for pointer in list_units(retriever) if pointer.startswith("/paths/x-internal")]
    assert (list_units(retriever, "operation"), extension_units) == (["/paths/~1pets/get"], [])


def test_component_named_like_an_extension_is_a_unit(change_document):
    header = {"name": "X-Request-ID", "in": "header"}
    component = {**header, "schema": {"$ref": "#/components/schemas/RequestId"}}
    changes = {
        ("components", "schemas", "RequestId"): {"type": "string"},
        ("components", "parameters"): {"x-request-id": component},
    }
    retriever = OpenAPI30Retriever(json.dumps(change_document("3.0", changes)))
    pointer = "/components/parameters/x-request-id"
    # The name is no extension key, so the reference inside the component is followed.
    expanded = {**header, "schema": {"type": "string"}}
    assert (pointer in list_units(retriever), retriever.get(pointer).value) == (True, expanded)


def test_swagger_parameter_named_like_an_extension_is_a_unit(change_document):
    header = {"name": "X-Request-ID", "in": "header", "type": "string"}
    document = change_document("2.0", {("parameters",): {"x-request-id": header}})
    retriever = Swagger20Retriever(json.dumps(document))
    pointer = "/parameters/x-request-id"
    assert (pointer in list_units(retriever), retriever.get(pointer).value) == (True, header)


@pytest.mark.parametrize(
    ("retriever_class", "version", "location", "component", "site"),
    [
        pytest.param(
            OpenAPI30Retriever,
            "3.0",
            ("components", "parameters"),
            {"$ref": "#/components/parameters/Missing"},
            "/components/parameters/x-request-id",
            id="3.0",
        ),
        pytest.param(
            Swagger20Retriever,
            "2.0",
            ("parameters",),
            {"name": "request", "in": "body", "schema": {"$ref": "#/definitions/Missing"}},
            "/parameters/x-request-id/schema",
            id="2.0",
        ),
    ],
)
def test_dangling_reference_of_a_component_named_like_an_extension_is_diagnosed(
    change_document, retriever_class, version, location, component, site
):
    document = change_document(version, {location: {"x-request-id": component}})
    diagnostics = retriever_class(json.dumps(document)).diagnostics
    # The spec does not say whether the pointer is the reference object's or its $ref key's.
    assert [entry.pointer.removesuffix("/$ref") for entry in diagnostics] == [site]


def test_every_unit_pointer_names_a_node_of_the_document_as_written(change_document, json_pointers):
    changes = {
        ("paths", "/pets", "get", "cache"): 60,
        ("paths", "/pets~old/{id}"): {"get": {"responses": {"200": {"description": "One."}}}},
    }
    written = change_document("3.0", changes)
    pointers = list_units(OpenAPI30Retriever(json.dumps(written)))
    unresolved = [pointer for pointer in pointers if json_pointers.resolve(written, pointer) is json_pointers.missing]
    assert ("/paths/~1pets~0old~1{id}/get" in pointers, unresolved) == (True, [])


def test_webhooks_only_document_builds_without_operation_units():
    document = {
        "openapi": "3.1.0",
        "info": {"title": "Pet events", "version": "1.0.0"},
        "webhooks": {"newPet": {"post": {"responses": {"200": {"description": "Received."}}}}},
    }
    retriever = OpenAPI31Retriever(json.dumps(document))
    assert (list_units(retriever, "operation"), "Pet events" in retriever.card) == ([], True)
