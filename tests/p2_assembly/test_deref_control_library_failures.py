"""Deref-control on an operation langchain-core's dereference_refs cannot process (.spec/p2-assembly-card.md,
Addendum 3, requirement 55; ticket #57).

Deref-control is the library's output, defects included. When dereference_refs cannot process an operation (a
$ref whose pointer is ~1-escaped or percent-encoded, or a schema property named $ref), that operation's
deref-control render is recorded as a library failure with the library's error. Like a render over the node cap
(requirement 31), it has no text, fits no budget, is reported separately from the token statistics, so it carries
no token count, and does not stop the run: render_operation returns its six renders instead of raising. The other
five policies render the operation as usual. The library's error is asserted only as a non-empty string: the spec
gives it no wording.

The hand document is built through the real OpenAPI adapter, as tests/p2_assembly/test_reference_policy_renders.py
builds its own. listBreeds and getBreed hold their response schemas inline and reference nothing.
getBreedStandard references getBreed's response schema by a pointer whose {breedId} is percent-encoded (and whose
slashes are ~1-escaped, as every pointer into a path is); getBreedSummary references listBreeds' response schema
by a pointer that is ~1-escaped only; getManifest references Manifest, which has a property named $ref. listBreeds
shares the document with them and deref-control processes it: a library failure belongs to one operation.
"""

import copy
import json

import pytest
from pairing import paired

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import render_operation

SHA = "4e07408562bedb8b60ce05c1decfe3ad16b72230967de01f640b7e4729b49fce"
NAME = "registry.json"
SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
JSON_SERIALISATIONS = ["pretty", "minified"]
OTHER_POLICIES = ["pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]

LIST_BREEDS = "registry.json#/paths/~1breeds/get"
GET_BREED_STANDARD = "registry.json#/paths/~1breeds~1{breedId}~1standard/get"
GET_BREED_SUMMARY = "registry.json#/paths/~1breeds~1summary/get"
GET_MANIFEST = "registry.json#/paths/~1manifests/get"

PERCENT_ENCODED_REF = "#/paths/~1breeds~1%7BbreedId%7D/get/responses/200/content/application~1json/schema"
TILDE_ESCAPED_REF = "#/paths/~1breeds/get/responses/200/content/application~1json/schema"

LIST_BREEDS_OPERATION = {
    "operationId": "listBreeds",
    "responses": {
        "200": {
            "content": {"application/json": {"schema": {"items": {"type": "string"}, "type": "array"}}},
            "description": "The registered breed names",
        },
    },
}
GET_BREED_OPERATION = {
    "operationId": "getBreed",
    "parameters": [{"in": "path", "name": "breedId", "required": True, "schema": {"type": "string"}}],
    "responses": {
        "200": {
            "content": {
                "application/json": {
                    "schema": {
                        "properties": {
                            "breedName": {"description": "Name the kennel club registers", "type": "string"},
                        },
                        "type": "object",
                    },
                },
            },
            "description": "The breed",
        },
    },
}
GET_BREED_STANDARD_OPERATION = {
    "operationId": "getBreedStandard",
    "parameters": [{"in": "path", "name": "breedId", "required": True, "schema": {"type": "string"}}],
    "responses": {
        "200": {
            "content": {"application/json": {"schema": {"$ref": PERCENT_ENCODED_REF}}},
            "description": "The breed standard",
        },
    },
}
GET_BREED_SUMMARY_OPERATION = {
    "operationId": "getBreedSummary",
    "responses": {
        "200": {
            "content": {"application/json": {"schema": {"$ref": TILDE_ESCAPED_REF}}},
            "description": "The breed summary",
        },
    },
}
GET_MANIFEST_OPERATION = {
    "operationId": "getManifest",
    "responses": {
        "200": {
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Manifest"}}},
            "description": "The registry manifest",
        },
    },
}
MANIFEST = {
    "properties": {
        "$ref": {"description": "Location the manifest points at, kept as written", "type": "string"},
        "kind": {"description": "Resource kind", "type": "string"},
    },
    "type": "object",
}

REGISTRY = {
    "openapi": "3.0.3",
    "info": {"title": "Breed Registry Service", "version": "2.2.0"},
    "paths": {
        "/breeds": {"get": LIST_BREEDS_OPERATION},
        "/breeds/summary": {"get": GET_BREED_SUMMARY_OPERATION},
        "/breeds/{breedId}": {"get": GET_BREED_OPERATION},
        "/breeds/{breedId}/standard": {"get": GET_BREED_STANDARD_OPERATION},
        "/manifests": {"get": GET_MANIFEST_OPERATION},
    },
    "components": {"schemas": {"Manifest": MANIFEST}},
}

LIBRARY_FAILURE_CASES = [
    pytest.param(GET_BREED_STANDARD, id="percent-encoded-pointer"),
    pytest.param(GET_BREED_SUMMARY, id="tilde-escaped-pointer"),
    pytest.param(GET_MANIFEST, id="property-named-ref"),
]


@pytest.fixture(scope="module")
def registry_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the registry document."""
    return OpenApiAdapter().build(copy.deepcopy(REGISTRY), NAME, SHA)


def rendered_object(text):
    """The object a JSON render holds below its method-and-path first line."""
    return json.loads(text.split("\n", 1)[1])


@pytest.mark.parametrize("operation", LIBRARY_FAILURE_CASES)
def test_deref_control_render_of_an_operation_the_library_cannot_process_returns_all_six_serialisations(
    operation, registry_graph
):
    renders = render_operation(registry_graph, operation, "deref-control")
    assert sorted(renders) == SIX


@pytest.mark.parametrize("operation", LIBRARY_FAILURE_CASES)
def test_deref_control_records_a_library_failure_for_an_operation_the_library_cannot_process(operation, registry_graph):
    renders = render_operation(registry_graph, operation, "deref-control")
    assert {
        serialisation: type(render.library_failure) is str and render.library_failure != ""
        for serialisation, render in renders.items()
    } == {
        "flat-paths": True,
        "minified": True,
        "pretty": True,
        "ts-like": True,
        "unquoted": True,
        "yaml": True,
    }


@pytest.mark.parametrize("operation", LIBRARY_FAILURE_CASES)
def test_deref_control_library_failure_has_no_text(operation, registry_graph):
    renders = render_operation(registry_graph, operation, "deref-control")
    assert {serialisation: render.text for serialisation, render in renders.items()} == {
        "flat-paths": "",
        "minified": "",
        "pretty": "",
        "ts-like": "",
        "unquoted": "",
        "yaml": "",
    }


@pytest.mark.parametrize("operation", LIBRARY_FAILURE_CASES)
def test_deref_control_library_failure_has_no_token_count(operation, registry_graph):
    renders = render_operation(registry_graph, operation, "deref-control")
    assert {serialisation: render.tokens for serialisation, render in renders.items()} == {
        "flat-paths": None,
        "minified": None,
        "pretty": None,
        "ts-like": None,
        "unquoted": None,
        "yaml": None,
    }


@pytest.mark.parametrize("operation", LIBRARY_FAILURE_CASES)
def test_deref_control_library_failure_has_no_round_trip_result(operation, registry_graph):
    renders = render_operation(registry_graph, operation, "deref-control")
    assert {serialisation: render.is_round_trip for serialisation, render in renders.items()} == {
        "flat-paths": None,
        "minified": None,
        "pretty": None,
        "ts-like": None,
        "unquoted": None,
        "yaml": None,
    }


@pytest.mark.parametrize(
    ("operation", "budget"),
    paired(
        LIBRARY_FAILURE_CASES, [pytest.param(1000, id="1k"), pytest.param(4000, id="4k"), pytest.param(16000, id="16k")]
    ),
)
def test_deref_control_library_failure_fits_no_budget(operation, budget, registry_graph):
    renders = render_operation(registry_graph, operation, "deref-control")
    assert {serialisation: render.fits(budget) for serialisation, render in renders.items()} == {
        "flat-paths": False,
        "minified": False,
        "pretty": False,
        "ts-like": False,
        "unquoted": False,
        "yaml": False,
    }


def test_deref_control_records_no_library_failure_for_an_operation_the_library_processes(registry_graph):
    renders = render_operation(registry_graph, LIST_BREEDS, "deref-control")
    assert {serialisation: render.library_failure for serialisation, render in renders.items()} == {
        "flat-paths": None,
        "minified": None,
        "pretty": None,
        "ts-like": None,
        "unquoted": None,
        "yaml": None,
    }


@pytest.mark.parametrize(("operation", "policy"), paired(LIBRARY_FAILURE_CASES, OTHER_POLICIES))
def test_other_policy_records_no_library_failure_for_an_operation_deref_control_cannot_process(
    operation, policy, registry_graph
):
    renders = render_operation(registry_graph, operation, policy)
    assert {serialisation: render.library_failure for serialisation, render in renders.items()} == {
        "flat-paths": None,
        "minified": None,
        "pretty": None,
        "ts-like": None,
        "unquoted": None,
        "yaml": None,
    }


@pytest.mark.parametrize(
    ("operation", "first_line", "policy"),
    paired(
        [
            pytest.param(GET_BREED_STANDARD, "GET /breeds/{breedId}/standard", id="percent-encoded-pointer"),
            pytest.param(GET_BREED_SUMMARY, "GET /breeds/summary", id="tilde-escaped-pointer"),
            pytest.param(GET_MANIFEST, "GET /manifests", id="property-named-ref"),
        ],
        OTHER_POLICIES,
    ),
)
def test_other_policy_renders_an_operation_deref_control_cannot_process_from_its_method_and_path(
    operation, first_line, policy, registry_graph
):
    renders = render_operation(registry_graph, operation, policy)
    assert {serialisation: render.text.split("\n")[0] for serialisation, render in renders.items()} == {
        "flat-paths": first_line,
        "minified": first_line,
        "pretty": first_line,
        "ts-like": first_line,
        "unquoted": first_line,
        "yaml": first_line,
    }


@pytest.mark.parametrize(
    ("operation", "whole", "serialisation"),
    paired(
        [
            pytest.param(GET_BREED_STANDARD, GET_BREED_STANDARD_OPERATION, id="percent-encoded-pointer"),
            pytest.param(GET_BREED_SUMMARY, GET_BREED_SUMMARY_OPERATION, id="tilde-escaped-pointer"),
            pytest.param(GET_MANIFEST, GET_MANIFEST_OPERATION, id="property-named-ref"),
        ],
        JSON_SERIALISATIONS,
    ),
)
def test_pointers_render_of_an_operation_deref_control_cannot_process_is_the_operation_as_written(
    serialisation, operation, whole, registry_graph
):
    text = render_operation(registry_graph, operation, "pointers")[serialisation].text
    assert rendered_object(text) == whole
