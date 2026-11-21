"""A property's name is a name, not an extension or a reference, under inline-stub and the budgeted policies
(.spec/p2-assembly-card.md, Behaviour 3 and 4; the adapter's rule, jsonrag.openapi.NAME_MAPS: "an x- or $ref key
in one is a name, such as Kubernetes' x-kubernetes-validations property, not an extension or a reference").

The hand document is built through the real OpenAPI adapter, as tests/p2_assembly/test_reference_policy_renders.py
builds its own. getDeployment references Deployment, whose property x-kubernetes-validations references Rule: the
property is expanded like any other entry, so Rule is inlined there. getManifest references Manifest, which has a
property named $ref whose schema is a plain string schema: it is kept as a property, not read as a reference.
Every render here is small, so each budgeted policy keeps the whole expansion. Deref-control on a property named
$ref is a library failure (requirement 55), asserted in tests/p2_assembly/test_deref_control_library_failures.py;
pointers expands nothing.
"""

import copy
import json

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import render_operation

SHA = "9a8b7c6d5e4f30211203f4e5d6c7b8a99a8b7c6d5e4f30211203f4e5d6c7b8a9"
NAME = "kubernetes.json"
JSON_SERIALISATIONS = ["pretty", "minified"]
STUB_MARKER_POLICIES = ["inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]

GET_DEPLOYMENT = "kubernetes.json#/paths/~1deployments/get"
GET_MANIFEST = "kubernetes.json#/paths/~1manifests/get"

DEPLOYMENT = {
    "properties": {
        "replicas": {"description": "Desired pod count", "type": "integer"},
        "x-kubernetes-validations": {"$ref": "#/components/schemas/Rule"},
    },
    "type": "object",
}
RULE = {
    "properties": {"rule": {"description": "CEL expression the API server evaluates", "type": "string"}},
    "type": "object",
}
MANIFEST = {
    "properties": {
        "$ref": {"description": "Location the manifest points at, kept as written", "type": "string"},
        "kind": {"description": "Resource kind", "type": "string"},
    },
    "type": "object",
}

KUBERNETES = {
    "openapi": "3.0.3",
    "info": {"title": "Cluster Workload Service", "version": "1.31.0"},
    "paths": {
        "/deployments": {
            "get": {
                "operationId": "getDeployment",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Deployment"}}},
                        "description": "The deployment",
                    },
                },
            },
        },
        "/manifests": {
            "get": {
                "operationId": "getManifest",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Manifest"}}},
                        "description": "The manifest",
                    },
                },
            },
        },
    },
    "components": {"schemas": {"Deployment": DEPLOYMENT, "Manifest": MANIFEST, "Rule": RULE}},
}


@pytest.fixture(scope="module")
def kubernetes_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the kubernetes document."""
    return OpenApiAdapter().build(copy.deepcopy(KUBERNETES), NAME, SHA)


def rendered_object(text):
    """The object a JSON render holds below its method-and-path first line."""
    return json.loads(text.split("\n", 1)[1])


@pytest.mark.parametrize("policy", STUB_MARKER_POLICIES)
@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_stub_marker_policy_expands_a_property_named_like_an_extension(serialisation, policy, kubernetes_graph):
    text = render_operation(kubernetes_graph, GET_DEPLOYMENT, policy)[serialisation].text
    assert rendered_object(text)["responses"]["200"]["content"]["application/json"]["schema"] == {
        "properties": {
            "replicas": {"description": "Desired pod count", "type": "integer"},
            "x-kubernetes-validations": {
                "properties": {"rule": {"description": "CEL expression the API server evaluates", "type": "string"}},
                "type": "object",
            },
        },
        "type": "object",
    }


@pytest.mark.parametrize("policy", STUB_MARKER_POLICIES)
@pytest.mark.parametrize("serialisation", JSON_SERIALISATIONS)
def test_stub_marker_policy_keeps_a_property_named_ref_as_a_property(serialisation, policy, kubernetes_graph):
    text = render_operation(kubernetes_graph, GET_MANIFEST, policy)[serialisation].text
    assert rendered_object(text)["responses"]["200"]["content"]["application/json"]["schema"] == {
        "properties": {
            "$ref": {"description": "Location the manifest points at, kept as written", "type": "string"},
            "kind": {"description": "Resource kind", "type": "string"},
        },
        "type": "object",
    }
