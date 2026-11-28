"""The preflight's steps on the corpus's worst-case inputs (.epf3/spec/p3-agent-card.md, Addendum 1 requirement 71,
requirements 40 and 51; ticket #107 criterion 7).

Requirement 71: per workload, the operation with the largest unexpanded render, the operation with the deepest reference
chain, the operation whose inline-stub render is largest, and the specification with the most operations; plus the
largest list stage 3a can build (16k). Requirement 40: each step has a fixed bound, 60 seconds unless the card names
another, and the preflight runs offline with no spend.

The graphs are two hand documents built through the real adapter: W-GURU's with three operations, one of them reaching a
chain of three components, and W-BIG's with two. Two workloads give 4 x 2 + 1 = 9 steps (one step per input
requirement 71 names, none merged when one operation is the worst case on two counts).

The picks are pinned on four more hand documents whose worst cases are known by construction, two specifications a
workload, so a pick that searched one specification, or took a smallest render, a shallowest chain or the fewest
operations, names another input:

- W-GURU: guru-desk.json has three operations, among them POST /kennels, whose request body reaches Kennel, Run and Gate,
  a chain of three references (every other operation has none); guru-notes.json has two, among them GET /notes, described
  by 600 words, the largest render under any policy (no other operation holds more than 5 words or a few small schemas).
- W-BIG: big-carts.json has four operations, among them POST /carts, described by 300 words, the largest render, and
  PUT /carts-current, whose request body reaches Cart and Line, a chain of two; big-ledger.json has one.

Per workload the picks come in step order: the largest unexpanded render, the deepest reference chain, the largest
inline-stub render, the specification with the most operations. Here one operation is the largest render under every
policy, so the unexpanded and inline-stub picks are the same operation. The 16k list is on big-carts.json, the
specification with the most operations of all (four, against guru-desk.json's three). An operation is named by its unit
id, the document's name and the operation's JSON Pointer.
"""

import copy

import pytest
import tiktoken

from jsonrag.openapi import OpenApiAdapter
from jsonrag.preflight import run_preflight
from p3_agent.worst_case import LARGEST_LIST, MOST_OPERATIONS, worst_case_picks, worst_case_steps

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
                "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Kennel"}}}},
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


def answered(operation_id, **operation):
    """An operation answering 200, with the fields given."""
    return {"operationId": operation_id, **operation, "responses": {"200": {"description": "ok"}}}


def body_of(component):
    """A JSON request body whose schema is a reference to the component named."""
    return {"content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{component}"}}}}


def refers_to(component):
    """An object schema whose one property is a reference to the component named."""
    return {"type": "object", "properties": {"next": {"$ref": f"#/components/schemas/{component}"}}}


DESK_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Desk", "version": "1.0.0"},
    "paths": {
        "/kennels": {
            "get": answered("listKennels", description=described(5)),
            "post": answered("addKennel", requestBody=body_of("Kennel")),
        },
        "/kennel-search": {"get": answered("searchKennels")},
    },
    "components": {
        "schemas": {
            "Kennel": refers_to("Run"),
            "Run": refers_to("Gate"),
            "Gate": {"type": "string"},
        }
    },
}

NOTES_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Notes", "version": "1.0.0"},
    "paths": {
        "/notes": {
            "get": answered("listNotes", description=described(600)),
            "post": answered("addNote"),
        }
    },
}

CARTS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Cart Desk", "version": "1.0.0"},
    "paths": {
        "/carts": {
            "post": answered("createCart", description=described(300)),
            "get": answered("listCarts"),
        },
        "/carts-current": {
            "put": answered("replaceCart", requestBody=body_of("Cart")),
            "delete": answered("dropCart"),
        },
    },
    "components": {"schemas": {"Cart": refers_to("Line"), "Line": {"type": "string"}}},
}

LEDGER_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Cart Ledger", "version": "1.0.0"},
    "paths": {"/ledger": {"get": answered("readLedger")}},
}

PICK_SHAS = {
    "guru-desk.json": "3c4d5e6f7a8b9c0d3c4d5e6f7a8b9c0d3c4d5e6f7a8b9c0d3c4d5e6f7a8b9c0d",
    "guru-notes.json": "4d5e6f7a8b9c0d1e4d5e6f7a8b9c0d1e4d5e6f7a8b9c0d1e4d5e6f7a8b9c0d1e",
    "big-carts.json": "5e6f7a8b9c0d1e2f5e6f7a8b9c0d1e2f5e6f7a8b9c0d1e2f5e6f7a8b9c0d1e2f",
    "big-ledger.json": "6f7a8b9c0d1e2f3a6f7a8b9c0d1e2f3a6f7a8b9c0d1e2f3a6f7a8b9c0d1e2f3a",
}

# Per workload: the largest render (unexpanded and inline-stub) and the deepest reference chain, as unit ids.
LARGEST_RENDER = {"w-guru": "guru-notes.json#/paths/~1notes/get", "w-big": "big-carts.json#/paths/~1carts/post"}
DEEPEST_CHAIN = {
    "w-guru": "guru-desk.json#/paths/~1kennels/post",
    "w-big": "big-carts.json#/paths/~1carts-current/put",
}
# Per workload: the specification with the most operations.
MOST_OPERATIONS_OF = {"w-guru": "guru-desk.json", "w-big": "big-carts.json"}


@pytest.fixture(scope="module")
def pick_graphs():
    """The four pick documents as unit graphs, by name."""
    adapter = OpenApiAdapter()
    documents = {
        "guru-desk.json": DESK_DOCUMENT,
        "guru-notes.json": NOTES_DOCUMENT,
        "big-carts.json": CARTS_DOCUMENT,
        "big-ledger.json": LEDGER_DOCUMENT,
    }
    return {
        name: adapter.build(copy.deepcopy(document), name, PICK_SHAS[name]) for name, document in documents.items()
    }


@pytest.fixture(scope="module")
def by_workload(pick_graphs):
    """The specifications of each workload, the smaller first in W-BIG and the one with fewer operations last in W-GURU."""
    return {
        "w-guru": [pick_graphs["guru-desk.json"], pick_graphs["guru-notes.json"]],
        "w-big": [pick_graphs["big-ledger.json"], pick_graphs["big-carts.json"]],
    }


@pytest.fixture(scope="module")
def picks(by_workload):
    """worst_case_picks over the pick documents."""
    return worst_case_picks(by_workload)


def picks_of(picks, workload):
    """The picks of one workload, in step order."""
    return [pick for pick in picks if pick.workload == workload]


def test_largest_unexpanded_render_pick_is_each_workload_s_largest_operation(picks):
    found = {workload: picks_of(picks, workload)[0].operation for workload in LARGEST_RENDER}
    assert found == LARGEST_RENDER


def test_deepest_reference_chain_pick_is_each_workload_s_deepest_operation(picks):
    found = {workload: picks_of(picks, workload)[1].operation for workload in DEEPEST_CHAIN}
    assert found == DEEPEST_CHAIN


def test_largest_inline_stub_render_pick_is_each_workload_s_largest_operation(picks):
    found = {workload: picks_of(picks, workload)[2].operation for workload in LARGEST_RENDER}
    assert found == LARGEST_RENDER


def test_most_operations_pick_is_each_workload_s_specification_with_the_most_operations(picks, pick_graphs):
    found = {workload: picks_of(picks, workload)[3] for workload in MOST_OPERATIONS_OF}
    shown = {
        workload: (pick.kind, pick.graph == pick_graphs[MOST_OPERATIONS_OF[workload]], pick.operation)
        for workload, pick in found.items()
    }
    assert shown == {"w-guru": (MOST_OPERATIONS, True, None), "w-big": (MOST_OPERATIONS, True, None)}


def test_largest_16k_list_pick_is_on_the_specification_with_the_most_operations_of_all(picks, pick_graphs):
    lists = [pick for pick in picks if pick.workload is None]
    assert [(pick.kind, pick.graph == pick_graphs["big-carts.json"]) for pick in lists] == [(LARGEST_LIST, True)]


def test_worst_case_steps_take_one_step_a_pick(by_workload, picks):
    assert (len(picks), len(worst_case_steps(by_workload))) == (WORST_CASE_STEPS, WORST_CASE_STEPS)
