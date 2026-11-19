"""Renders stage 2a keeps out of its token statistics (.spec/p2-assembly-card.md, Failure and edge behaviour 31;
Addendum 3, requirement 55; ticket #58 criterion 4).

A render that passes 2,000,000 nodes is recorded as over the cap, counts as fitting no budget, is reported separately
from the token statistics, and does not stop the run. A deref-control render that dereference_refs cannot process is
recorded as a library failure with the library's error, and is handled the same way, beside the over-cap renders.
Measurements records each as an Excluded entry, and its cells carry no token count. The over-cap entry's error and
every entry's operation field are not asserted: the spec gives neither a form. Whether one entry is recorded per
policy or per serialisation is not stated, so the entries are compared as a set.

The fan-out document is tests/p2_assembly/test_render_node_cap.py's: Tier0 to Tier21 each reference the next tier
twice, so deref-control copies Tier22 2^22 times, past the cap, while inline-stub and the budgeted policies mark
every revisit $seen and stay small. The registry document holds getManifest, whose Manifest has a property named
$ref, which dereference_refs cannot process (tests/p2_assembly/test_deref_control_library_failures.py), and
listBreeds, which holds its schema inline. Each over-cap or failing operation is measured once for the module,
because reaching the cap is the expensive part and no test changes it.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.stage_2a import Measurements

SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
DEREF_CONTROL_CELL_KEYS = [("deref-control", serialisation) for serialisation in SIX]
OTHER_POLICIES = ["pointers", "inline-stub", "budgeted-1k", "budgeted-4k", "budgeted-16k"]
OTHER_POLICY_CELL_KEYS = sorted((policy, serialisation) for policy in OTHER_POLICIES for serialisation in SIX)

FAN_OUT_SHA = "b5bb9d8014a0f9b1d61e21e796d78dccdf1352f23cd32812f4850b878ae4944c"
FAN_OUT_NAME = "fanout.json"
FAN_OUT_TIERS = 22
LIST_TIERS = "fanout.json#/paths/~1tiers/get"

FAN_OUT = {
    "openapi": "3.0.3",
    "info": {"title": "Tier Fan-out Service", "version": "0.9.0"},
    "paths": {
        "/tiers": {
            "get": {
                "operationId": "listTiers",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Tier0"}}},
                        "description": "The tiers",
                    },
                },
            },
        },
    },
    "components": {
        "schemas": {
            **{
                f"Tier{tier}": {
                    "properties": {
                        "left": {"$ref": f"#/components/schemas/Tier{tier + 1}"},
                        "right": {"$ref": f"#/components/schemas/Tier{tier + 1}"},
                    },
                    "type": "object",
                }
                for tier in range(FAN_OUT_TIERS)
            },
            f"Tier{FAN_OUT_TIERS}": {"type": "string"},
        },
    },
}

REGISTRY_SHA = "4e07408562bedb8b60ce05c1decfe3ad16b72230967de01f640b7e4729b49fce"
REGISTRY_NAME = "registry.json"
GET_MANIFEST = "registry.json#/paths/~1manifests/get"
LIST_BREEDS = "registry.json#/paths/~1breeds/get"

REGISTRY = {
    "openapi": "3.0.3",
    "info": {"title": "Breed Registry Service", "version": "2.2.0"},
    "paths": {
        "/breeds": {
            "get": {
                "operationId": "listBreeds",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"items": {"type": "string"}, "type": "array"}}},
                        "description": "The registered breed names",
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
                        "description": "The registry manifest",
                    },
                },
            },
        },
    },
    "components": {
        "schemas": {
            "Manifest": {
                "properties": {
                    "$ref": {"description": "Location the manifest points at, kept as written", "type": "string"},
                    "kind": {"description": "Resource kind", "type": "string"},
                },
                "type": "object",
            },
        },
    },
}


def build_registry_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the registry document."""
    return OpenApiAdapter().build(copy.deepcopy(REGISTRY), REGISTRY_NAME, REGISTRY_SHA)


@pytest.fixture(scope="module")
def over_cap_measurements(model_counter):
    """listTiers measured once for W-BIG: its deref-control render passes the node cap."""
    measurements = Measurements(model_counter)
    reported = []
    graph = OpenApiAdapter().build(copy.deepcopy(FAN_OUT), FAN_OUT_NAME, FAN_OUT_SHA)
    measurements.measure("w-big", FAN_OUT_NAME, graph, LIST_TIERS, reported.append)
    return measurements


@pytest.fixture(scope="module")
def library_failure_measurements(model_counter):
    """getManifest measured once for W-GURU: dereference_refs cannot process it."""
    measurements = Measurements(model_counter)
    reported = []
    measurements.measure("w-guru", REGISTRY_NAME, build_registry_graph(), GET_MANIFEST, reported.append)
    return measurements


def test_render_past_the_node_cap_is_recorded_as_excluded_over_the_cap(over_cap_measurements):
    assert {
        (excluded.workload, excluded.document, excluded.policy, excluded.reason)
        for excluded in over_cap_measurements.excluded
    } == {("w-big", "fanout.json", "deref-control", "over the node cap")}


def test_render_past_the_node_cap_leaves_its_cells_without_token_counts(over_cap_measurements):
    assert (
        sorted((cell.policy, cell.serialisation) for cell in over_cap_measurements.cells if cell.tokens is None)
        == DEREF_CONTROL_CELL_KEYS
    )


def test_render_past_the_node_cap_does_not_stop_the_operations_other_cells(over_cap_measurements):
    assert (
        sorted((cell.policy, cell.serialisation) for cell in over_cap_measurements.cells if cell.tokens is not None)
        == OTHER_POLICY_CELL_KEYS
    )


def test_library_failure_is_recorded_as_excluded_with_its_reason(library_failure_measurements):
    assert {
        (excluded.workload, excluded.document, excluded.policy, excluded.reason)
        for excluded in library_failure_measurements.excluded
    } == {("w-guru", "registry.json", "deref-control", "library failure")}


def test_library_failure_is_recorded_with_the_library_error(library_failure_measurements):
    # The spec gives the library's error no wording, so it is asserted as a non-empty string.
    assert {
        type(excluded.error) is str and excluded.error != "" for excluded in library_failure_measurements.excluded
    } == {True}


def test_library_failure_leaves_its_cells_without_token_counts(library_failure_measurements):
    assert (
        sorted((cell.policy, cell.serialisation) for cell in library_failure_measurements.cells if cell.tokens is None)
        == DEREF_CONTROL_CELL_KEYS
    )


def test_library_failure_does_not_stop_the_operations_other_cells(library_failure_measurements):
    assert (
        sorted(
            (cell.policy, cell.serialisation) for cell in library_failure_measurements.cells if cell.tokens is not None
        )
        == OTHER_POLICY_CELL_KEYS
    )


def test_operation_the_library_processes_under_the_cap_is_not_excluded(model_counter):
    measurements = Measurements(model_counter)
    reported = []
    measurements.measure("w-guru", REGISTRY_NAME, build_registry_graph(), LIST_BREEDS, reported.append)
    assert measurements.excluded == []
