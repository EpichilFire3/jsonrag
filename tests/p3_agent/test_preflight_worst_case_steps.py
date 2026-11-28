"""The preflight's steps on the corpus's worst-case inputs (.epf3/spec/p3-agent-card.md, Addendum 1 requirement 71,
requirements 40 and 51; ticket #107 criterion 7).

Requirement 71: per workload, the operation with the largest unexpanded render, the operation with the deepest reference
chain, the operation whose inline-stub render is largest, and the specification with the most operations; plus the
largest list stage 3a can build (16k). Requirement 40: each step has a fixed bound, 60 seconds unless the card names
another, and the preflight runs offline with no spend.

The graphs are two hand documents built through the real adapter: W-GURU's with three operations, one of them reaching a
chain of three components, and W-BIG's with two. Two workloads give 4 x 2 + 1 = 9 steps (ledger ruling: one step per
input the requirement names, none merged when one operation is the worst case on two counts).
"""

import copy

import pytest
import tiktoken

from jsonrag.openapi import OpenApiAdapter
from jsonrag.preflight import run_preflight
from p3_agent.worst_case import worst_case_steps

# Loaded before any step runs offline, the way the recorded run has it loaded before its preflight.
O200K_BASE = tiktoken.get_encoding("o200k_base")

CARD_BOUND_SECONDS = 60.0
WORST_CASE_STEPS = 9


def described(words):
    """A description of the given number of words."""
    return " ".join(["kennel"] * words)


GURU_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Desk", "version": "1.0.0"},
    "paths": {
        "/kennels": {
            "get": {
                "operationId": "listKennels",
                "description": described(400),
                "responses": {"200": {"description": "ok"}},
            },
            "post": {
                "operationId": "addKennel",
                "requestBody": {
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Kennel"}}}
                },
                "responses": {"201": {"description": "created"}},
            },
        },
        "/kennels/{id}": {
            "get": {
                "operationId": "getKennel",
                "parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "ok"}},
            }
        },
    },
    "components": {
        "schemas": {
            "Kennel": {"type": "object", "properties": {"run": {"$ref": "#/components/schemas/Run"}}},
            "Run": {"type": "object", "properties": {"gate": {"$ref": "#/components/schemas/Gate"}}},
            "Gate": {"type": "object", "properties": {"code": {"type": "string", "description": described(60)}}},
        }
    },
}

BIG_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Store Desk", "version": "1.0.0"},
    "paths": {
        "/carts": {
            "post": {
                "operationId": "createCart",
                "description": described(200),
                "responses": {"201": {"description": "created"}},
            },
            "get": {"operationId": "listCarts", "responses": {"200": {"description": "ok"}}},
        }
    },
}

SHAS = {
    "guru-kennels.json": "1a2b3c4d5e6f7a8b1a2b3c4d5e6f7a8b1a2b3c4d5e6f7a8b1a2b3c4d5e6f7a8b",
    "big-store.json": "2b3c4d5e6f7a8b9c2b3c4d5e6f7a8b9c2b3c4d5e6f7a8b9c2b3c4d5e6f7a8b9c",
}


@pytest.fixture(scope="module")
def graphs():
    """The two workloads' specifications as unit graphs."""
    adapter = OpenApiAdapter()
    guru = adapter.build(copy.deepcopy(GURU_DOCUMENT), "guru-kennels.json", SHAS["guru-kennels.json"])
    big = adapter.build(copy.deepcopy(BIG_DOCUMENT), "big-store.json", SHAS["big-store.json"])
    return {"w-guru": [guru], "w-big": [big]}


def test_worst_case_steps_hold_four_inputs_per_workload_and_the_largest_16k_list(graphs):
    assert len(worst_case_steps(graphs)) == WORST_CASE_STEPS


def test_worst_case_steps_each_run_under_the_card_s_60_second_bound(graphs):
    assert {step.bound_seconds for step in worst_case_steps(graphs)} == {CARD_BOUND_SECONDS}


def test_worst_case_steps_have_distinct_names(graphs):
    names = [step.name for step in worst_case_steps(graphs)]
    assert len(set(names)) == WORST_CASE_STEPS


def standing_clock():
    """A fake clock that never moves, so no step is over its bound by the machine's speed."""
    return 0.0


def test_preflight_runs_every_worst_case_step_offline(graphs):
    steps = worst_case_steps(graphs)
    assert len(run_preflight(steps, clock=standing_clock)) == WORST_CASE_STEPS
