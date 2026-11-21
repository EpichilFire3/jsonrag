"""The token share of `x-` keys per workload (.spec/p2-assembly-card.md, Behaviour 8; Addendum 4, requirement 58).

The x- share is taken per operation on its inline-stub + minified render: each x- member minified on its own, over
the render's tokens, the method-and-path line included. A workload's share is the unweighted mean of its operations'
shares; renders over the node cap are left out and counted.

The model tokenizers are the external boundary: Measurements gets tests/p2_assembly/conftest.py's fixed counter. The
notes document is built through the real OpenAPI adapter:
- getAnnotatedNote carries `x-notes`, 20,000 words of "hello" (about 20,000 o200k_base tokens), beside a render
  whose other text is a few dozen tokens, so its share is within 0.005 of 1.
- getPlainNote carries no x- key: its share is 0.
Measured together for W-GURU, the unweighted mean is within 0.005 of 0.5; pooling their tokens would give about
0.998, and leaving out the operation with no x- key would give 1. getAnnotatedNote is also measured alone for W-BIG.

The referenced-notes document's getReferencedNote carries no x- key itself: its 200 response references Note, whose
`x-notes` holds the 20,000 words. Inline-stub inlines Note, so the key's tokens are in the numerator and the share is
within 0.005 of 1; a share read on the pointers render, or only on the operation's own keys, would be about 0.
"""

import copy

import pytest

from jsonrag.openapi import OpenApiAdapter
from p2_assembly.stage_2a import Measurements

FRACTION = 0.005
HELLO_20000 = " ".join(["hello"] * 20000)

NOTES_SHA = "c4d9e1f0a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9"
NOTES_NAME = "notes.json"
GET_ANNOTATED_NOTE = "notes.json#/paths/~1notes~1annotated/get"
GET_PLAIN_NOTE = "notes.json#/paths/~1notes~1plain/get"

NOTES = {
    "openapi": "3.0.3",
    "info": {"title": "Shelter Notes Service", "version": "1.0.0"},
    "paths": {
        "/notes/annotated": {
            "get": {
                "operationId": "getAnnotatedNote",
                "responses": {"200": {"description": "The note"}},
                "x-notes": HELLO_20000,
            },
        },
        "/notes/plain": {
            "get": {
                "operationId": "getPlainNote",
                "responses": {"200": {"description": "The note"}},
            },
        },
    },
}


REFERENCED_SHA = "d5e0f2a1b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0"
REFERENCED_NAME = "referenced-notes.json"
GET_REFERENCED_NOTE = "referenced-notes.json#/paths/~1notes/get"

REFERENCED = {
    "openapi": "3.0.3",
    "info": {"title": "Shelter Referenced Notes Service", "version": "1.0.0"},
    "paths": {
        "/notes": {
            "get": {
                "operationId": "getReferencedNote",
                "responses": {
                    "200": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Note"}}},
                        "description": "The note",
                    },
                },
            },
        },
    },
    "components": {
        "schemas": {
            "Note": {
                "properties": {"text": {"type": "string"}},
                "type": "object",
                "x-notes": HELLO_20000,
            },
        },
    },
}


@pytest.fixture(scope="module")
def notes_shares(model_counter, read_table):
    """The shares table of both notes operations measured for W-GURU and the annotated one for W-BIG, by workload."""
    measurements = Measurements(model_counter)
    reported = []
    graph = OpenApiAdapter().build(copy.deepcopy(NOTES), NOTES_NAME, NOTES_SHA)
    measurements.measure("w-guru", NOTES_NAME, graph, GET_ANNOTATED_NOTE, reported.append)
    measurements.measure("w-guru", NOTES_NAME, graph, GET_PLAIN_NOTE, reported.append)
    measurements.measure("w-big", NOTES_NAME, graph, GET_ANNOTATED_NOTE, reported.append)
    _, records = read_table(measurements.share_table())
    return {record["workload"]: record for record in records}


@pytest.fixture(scope="module")
def referenced_note_shares(model_counter, read_table):
    """The W-GURU record of the shares table after getReferencedNote is measured alone for W-GURU."""
    measurements = Measurements(model_counter)
    reported = []
    graph = OpenApiAdapter().build(copy.deepcopy(REFERENCED), REFERENCED_NAME, REFERENCED_SHA)
    measurements.measure("w-guru", REFERENCED_NAME, graph, GET_REFERENCED_NOTE, reported.append)
    _, records = read_table(measurements.share_table())
    return {record["workload"]: record for record in records}["w-guru"]


def test_extension_token_share_counts_the_x_key_of_a_referenced_component(referenced_note_shares):
    assert float(referenced_note_shares["extension_token_share"]) == pytest.approx(1.0, abs=FRACTION)


def test_extension_token_share_of_a_workload_is_the_unweighted_mean_over_its_operations(notes_shares):
    assert float(notes_shares["w-guru"]["extension_token_share"]) == pytest.approx(0.5, abs=FRACTION)


def test_extension_token_share_of_an_operation_whose_x_key_holds_almost_all_its_tokens_is_near_one(notes_shares):
    assert float(notes_shares["w-big"]["extension_token_share"]) == pytest.approx(1.0, abs=FRACTION)
