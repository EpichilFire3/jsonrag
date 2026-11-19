"""Inlined coverage weighted by field count (.spec/p2-assembly-card.md, Behaviour 6; Addendum 4, requirement 59).

A reachable schema component weighs its own `properties` count, at least 1. A wrapper component (a parameter,
response, request body, header or any other non-schema component) weighs 0, and its references are still followed.
An operation's coverage is its inlined weight over its reachable weight, and a cell's coverage is the unweighted mean
over the operations whose reachable weight is above 0; coverage_operations counts those operations.

The records document is the spec's Given: DogRecord declares 5 properties and Lineage none (weight 1), so a render
that inlines DogRecord and not Lineage covers 5/6. Lineage's description is 1,500 words of "hello", so budgeted-1k
cuts it and keeps DogRecord.
- getDogRecord's 200 response references DogRecord directly.
- getDogSummary's 200 response references the response component DogRecordResponse, a wrapper, which references
  DogRecord: the wrapper weighs 0, so its reachable weight is 6 and budgeted-1k covers 5/6 (6/7 if the wrapper
  weighed 1; nothing at all if its references were not followed).

The model tokenizers are the external boundary: Measurements gets tests/p2_assembly/conftest.py's fixed counter.
Both documents are built through the real OpenAPI adapter and measured for W-GURU:
- getDog reaches Dog (2 properties, weight 2) and Lineage (no properties, weight 1, its description 1,500 words of
  "hello"). Under budgeted-1k Lineage is cut: 2 of 3.
- listKennels references nothing: reachable weight 0, so it is left out of the mean.
- listOwners reaches Owner (2 properties) and Kennel (2 properties): weight 4, all of it small enough to be kept
  whole under budgeted-1k: 4 of 4.
So the budgeted-1k mean is (2/3 + 1) / 2, about 0.833: pooling the weights would give 6/7, about 0.857, and counting
listKennels as 0 or 1 would give about 0.556 or 0.889. Two operations enter every cell's mean.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.operation import measure_references
from p2_assembly.stage_2a import Measurements

SIX = ["flat-paths", "minified", "pretty", "ts-like", "unquoted", "yaml"]
FRACTION = 0.005
HELLO_1500 = " ".join(["hello"] * 1500)

KENNELS_SHA = "a3f1c0e9b8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f1e0d9c8b7a6f5e4d3c2b1"
KENNELS_NAME = "kennels.json"
GET_DOG = "kennels.json#/paths/~1dogs~1{dogId}/get"
LIST_KENNELS = "kennels.json#/paths/~1kennels/get"

KENNELS = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Registry Service", "version": "1.2.0"},
    "paths": {
        "/dogs/{dogId}": {
            "get": {
                "operationId": "getDog",
                "parameters": [{"in": "path", "name": "dogId", "required": True, "schema": {"type": "string"}}],
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Dog"}}},
                        "description": "The dog",
                    },
                },
            },
        },
        "/kennels": {
            "get": {
                "operationId": "listKennels",
                "responses": {"200": {"description": "The kennels"}},
            },
        },
    },
    "components": {
        "schemas": {
            "Dog": {
                "properties": {
                    "lineage": {"$ref": "#/components/schemas/Lineage"},
                    "name": {"description": "Registered call name", "type": "string"},
                },
                "type": "object",
            },
            "Lineage": {"description": HELLO_1500, "type": "string"},
        },
    },
}

OWNERS_SHA = "e2a7c9d1f3b5a7c9e1d3f5b7a9c1e3d5f7b9a1c3e5d7f9b1a3c5e7d9f1b3a5c7"
OWNERS_NAME = "owners.json"
LIST_OWNERS = "owners.json#/paths/~1owners/get"

OWNERS = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Owners Service", "version": "1.0.0"},
    "paths": {
        "/owners": {
            "get": {
                "operationId": "listOwners",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Owner"}}},
                        "description": "The owners",
                    },
                },
            },
        },
    },
    "components": {
        "schemas": {
            "Kennel": {
                "properties": {
                    "address": {"description": "Kennel street address", "type": "string"},
                    "licence": {"description": "Kennel licence number", "type": "string"},
                },
                "type": "object",
            },
            "Owner": {
                "properties": {
                    "fullName": {"description": "Owner full legal name", "type": "string"},
                    "kennel": {"$ref": "#/components/schemas/Kennel"},
                },
                "type": "object",
            },
        },
    },
}


RECORDS_SHA = "f6a1b3c5d7e9f1a3b5c7d9e1f3a5b7c9d1e3f5a7b9c1d3e5f7a9b1c3d5e7f9a1"
RECORDS_NAME = "records.json"
GET_DOG_RECORD = "records.json#/paths/~1dogs~1{dogId}~1record/get"
GET_DOG_SUMMARY = "records.json#/paths/~1dogs~1{dogId}~1summary/get"
DOG_ID = {"in": "path", "name": "dogId", "required": True, "schema": {"type": "string"}}

RECORDS = {
    "openapi": "3.0.3",
    "info": {"title": "Dog Records Service", "version": "1.0.0"},
    "paths": {
        "/dogs/{dogId}/record": {
            "get": {
                "operationId": "getDogRecord",
                "parameters": [DOG_ID],
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/DogRecord"}}},
                        "description": "The dog record",
                    },
                },
            },
        },
        "/dogs/{dogId}/summary": {
            "get": {
                "operationId": "getDogSummary",
                "parameters": [DOG_ID],
                "responses": {"200": {"$ref": "#/components/responses/DogRecordResponse"}},
            },
        },
    },
    "components": {
        "responses": {
            "DogRecordResponse": {
                "content": {"application/json": {"schema": {"$ref": "#/components/schemas/DogRecord"}}},
                "description": "The dog record",
            },
        },
        "schemas": {
            "DogRecord": {
                "properties": {
                    "breed": {"description": "Kennel club breed", "type": "string"},
                    "colour": {"description": "Coat colour", "type": "string"},
                    "lineage": {"$ref": "#/components/schemas/Lineage"},
                    "name": {"description": "Registered call name", "type": "string"},
                    "sex": {"description": "Dog or bitch", "type": "string"},
                },
                "type": "object",
            },
            "Lineage": {"description": HELLO_1500, "type": "string"},
        },
    },
}


def build_records_graph():
    """The unit graph the OpenAPI adapter builds from a copy of the records document."""
    return OpenApiAdapter().build(copy.deepcopy(RECORDS), RECORDS_NAME, RECORDS_SHA)


@pytest.mark.parametrize(
    "operation",
    [
        pytest.param(GET_DOG_RECORD, id="five-property-schema-inlined-propertyless-schema-cut"),
        pytest.param(GET_DOG_SUMMARY, id="response-wrapper-weighs-nothing"),
    ],
)
def test_cell_coverage_is_the_inlined_weight_over_the_reachable_weight(operation, model_counter):
    measurements = Measurements(model_counter)
    reported = []
    measurements.measure("w-big", RECORDS_NAME, build_records_graph(), operation, reported.append)
    assert {
        cell.serialisation: cell.coverage for cell in measurements.cells if cell.policy == "budgeted-1k"
    } == pytest.approx(dict.fromkeys(SIX, 5 / 6))


def test_references_of_a_wrapper_component_are_followed_and_weigh_only_their_schemas():
    assert sum(measure_references(build_records_graph(), GET_DOG_SUMMARY).weights.values()) == 6


@pytest.fixture(scope="module")
def coverage_cells(model_counter, read_table):
    """The cells table of getDog, listKennels and listOwners measured for W-GURU: its records."""
    measurements = Measurements(model_counter)
    reported = []
    kennels = OpenApiAdapter().build(copy.deepcopy(KENNELS), KENNELS_NAME, KENNELS_SHA)
    owners = OpenApiAdapter().build(copy.deepcopy(OWNERS), OWNERS_NAME, OWNERS_SHA)
    measurements.measure("w-guru", KENNELS_NAME, kennels, GET_DOG, reported.append)
    measurements.measure("w-guru", KENNELS_NAME, kennels, LIST_KENNELS, reported.append)
    measurements.measure("w-guru", OWNERS_NAME, owners, LIST_OWNERS, reported.append)
    _, records = read_table(measurements.cell_table())
    return records


def test_cell_coverage_mean_is_the_unweighted_mean_over_operations_with_reachable_weight(coverage_cells):
    assert {
        record["serialisation"]: float(record["coverage_mean"])
        for record in coverage_cells
        if record["policy"] == "budgeted-1k"
    } == pytest.approx(dict.fromkeys(SIX, 0.833), abs=FRACTION)


def test_cell_coverage_operations_counts_the_operations_with_reachable_weight(coverage_cells):
    assert {float(record["coverage_operations"]) for record in coverage_cells} == {2.0}
