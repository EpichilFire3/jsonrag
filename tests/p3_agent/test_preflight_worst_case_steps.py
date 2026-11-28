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
  a chain of three references (every other operation has fewer); guru-notes.json has two: GET /notes, described
  by 600 words, the largest render before any expansion, and POST /notes, whose request body is a reference to
  Note, a component described by 1,200 words. Unexpanded, POST /notes is its reference alone and GET /notes is
  the largest; the inline-stub render inlines the component an operation references, so POST /notes is the
  largest there. The two picks name different operations.
- W-BIG: big-carts.json has four operations: POST /carts described by 300 words, the largest render under every
  policy, GET /carts by 160, DELETE /carts-current by 80, and PUT /carts-current, with no description, whose
  request body reaches Cart and Line, a chain of two; big-ledger.json has one.

Each render pick is read by its kind, in step order per workload: the largest unexpanded render, the deepest reference
chain, the largest inline-stub render, then the specification with the most operations. The 16k list is on
big-carts.json, the specification with the most operations of all (four, against guru-desk.json's three).

The 16k list's ranking is pinned on one more hand document, big-shelves.json, with twelve operations, more than K (10),
beside guru-desk.json's three, so it is the specification with the most operations of all. /shelf-NN for NN from 01 to
12 carries 80 x (13 - NN) words, 960 down to 80, 80 words apart: an odd NN is a POST whose request body is a reference
to ShelfNN, a component described by those words, and an even NN is a GET described by them. Unexpanded, every POST is
its reference alone, so the GETs are the six largest renders; the inline-stub render inlines the component an
operation references, so by inline-stub render the operations rank 01, 02, ..., 12. The paths are written 12 first, so
document order is the reverse. The K operations whose inline-stub renders are largest, in descending order, are 01 to
10: a ranking by the unexpanded render starts at 02, one in document order or ascending starts at 12, and one with no
top-K cut holds 11 and 12. An operation is named by its unit id, the document's name and the operation's JSON Pointer.

The picks are searched over the whole corpus before the preflight's first step, so the search must end on the corpus
the run reads. W-BIG's stripe_spec3.json shares its components densely: from one operation about 900 components are
reachable, through cycles, and a walk that tries every chain of references through them never ends (the recorded run
of 2026-11-28 sat in it for 74 minutes and printed nothing). big-mesh.json is that shape in small: one operation whose
request body is a reference to Mesh00, and fourteen components Mesh00 to Mesh13, each an object with a property
referring to every other, so the chains from Mesh00 number about e x 13!, some 10^10, while the components number
fourteen and the reference sites 14 x 13 + 1 = 183. The search is observed by the references it resolves
(UnitGraph.resolve, which every walk and render calls, once a reference site it meets): a search polynomial in the
document resolves each site a bounded number of times, so it stays within (sites + 1)^2 resolves for the one
operation, and the walk over every chain passes that bound within its first few levels. The count stops the search
there, so it fails in milliseconds rather than running on.
"""

import copy

import pytest
import tiktoken

from jsonrag.openapi import OpenApiAdapter
from jsonrag.preflight import run_preflight
from p3_agent.worst_case import (
    MOST_OPERATIONS,
    MOST_OPERATIONS_BOUND_SECONDS,
    K,
    ListPick,
    RenderPick,
    SpecPick,
    worst_case_picks,
    worst_case_steps,
)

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


def test_worst_case_steps_run_under_the_card_s_bounds(graphs):
    bounds = {MOST_OPERATIONS in step.name: step.bound_seconds for step in worst_case_steps(graphs)}
    assert bounds == {True: MOST_OPERATIONS_BOUND_SECONDS, False: CARD_BOUND_SECONDS}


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
            "post": answered("addNote", requestBody=body_of("Note")),
        }
    },
    "components": {
        "schemas": {
            "Note": {"type": "object", "description": described(1200), "properties": {"text": {"type": "string"}}}
        }
    },
}

CARTS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Cart Desk", "version": "1.0.0"},
    "paths": {
        "/carts": {
            "post": answered("createCart", description=described(300)),
            "get": answered("listCarts", description=described(160)),
        },
        "/carts-current": {
            "put": answered("replaceCart", requestBody=body_of("Cart")),
            "delete": answered("dropCart", description=described(80)),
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

# The render kinds, as RenderPick.kind names them.
UNEXPANDED = "largest unexpanded render"
CHAIN = "deepest reference chain"
INLINE_STUB = "largest inline-stub render"

# Per workload: the largest unexpanded render, the largest inline-stub render and the deepest reference chain, as unit
# ids. In W-GURU the first two are different operations.
LARGEST_UNEXPANDED = {"w-guru": "guru-notes.json#/paths/~1notes/get", "w-big": "big-carts.json#/paths/~1carts/post"}
LARGEST_INLINE_STUB = {"w-guru": "guru-notes.json#/paths/~1notes/post", "w-big": "big-carts.json#/paths/~1carts/post"}
DEEPEST_CHAIN = {
    "w-guru": "guru-desk.json#/paths/~1kennels/post",
    "w-big": "big-carts.json#/paths/~1carts-current/put",
}
# Per workload: the specification with the most operations.
MOST_OPERATIONS_OF = {"w-guru": "guru-desk.json", "w-big": "big-carts.json"}

SHELVES_NAME = "big-shelves.json"
SHELVES_SHA = "7a8b9c0d1e2f3a4b7a8b9c0d1e2f3a4b7a8b9c0d1e2f3a4b7a8b9c0d1e2f3a4b"
SHELVES = range(1, 13)
# The shelves whose POST refers to a component: the odd ones.
REFERRING_SHELVES = range(1, 13, 2)


def shelf_words(number):
    """The words /shelf-NN carries: 960 for 01 down to 80 for 12."""
    return 80 * (13 - number)


def shelf_path(number):
    """/shelf-NN's one operation: a POST referring to ShelfNN for an odd NN, a GET described for an even one."""
    if number in REFERRING_SHELVES:
        return {"post": answered(f"addShelf{number:02d}", requestBody=body_of(f"Shelf{number:02d}"))}
    return {"get": answered(f"readShelf{number:02d}", description=described(shelf_words(number)))}


def shelf_component(number):
    """ShelfNN, an object described by /shelf-NN's words."""
    description = described(shelf_words(number))
    return {"type": "object", "description": description, "properties": {"text": {"type": "string"}}}


SHELVES_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Shelf Desk", "version": "1.0.0"},
    "paths": {f"/shelf-{number:02d}": shelf_path(number) for number in reversed(SHELVES)},
    "components": {"schemas": {f"Shelf{number:02d}": shelf_component(number) for number in REFERRING_SHELVES}},
}

# big-shelves.json's twelve operations by inline-stub render, largest first, derived by hand from the words above.
SHELVES_BY_INLINE_STUB_SIZE = (
    "big-shelves.json#/paths/~1shelf-01/post",
    "big-shelves.json#/paths/~1shelf-02/get",
    "big-shelves.json#/paths/~1shelf-03/post",
    "big-shelves.json#/paths/~1shelf-04/get",
    "big-shelves.json#/paths/~1shelf-05/post",
    "big-shelves.json#/paths/~1shelf-06/get",
    "big-shelves.json#/paths/~1shelf-07/post",
    "big-shelves.json#/paths/~1shelf-08/get",
    "big-shelves.json#/paths/~1shelf-09/post",
    "big-shelves.json#/paths/~1shelf-10/get",
    "big-shelves.json#/paths/~1shelf-11/post",
    "big-shelves.json#/paths/~1shelf-12/get",
)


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
    return {name: adapter.build(copy.deepcopy(document), name, PICK_SHAS[name]) for name, document in documents.items()}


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
    """The picks of one workload, in step order: its render picks and its specification pick."""
    return [pick for pick in picks if isinstance(pick, (RenderPick, SpecPick)) and pick.workload == workload]


def render_pick_at(picks, position):
    """Per workload, the kind and the operation of its pick at position in step order; None when that is no render
    pick."""
    found = {}
    for workload in MOST_OPERATIONS_OF:
        pick = picks_of(picks, workload)[position]
        found[workload] = (pick.kind, pick.found.operation) if isinstance(pick, RenderPick) else None
    return found


def test_largest_unexpanded_render_pick_is_each_workload_s_largest_operation(picks):
    expected = {workload: (UNEXPANDED, operation) for workload, operation in LARGEST_UNEXPANDED.items()}
    assert render_pick_at(picks, 0) == expected


def test_deepest_reference_chain_pick_is_each_workload_s_deepest_operation(picks):
    expected = {workload: (CHAIN, operation) for workload, operation in DEEPEST_CHAIN.items()}
    assert render_pick_at(picks, 1) == expected


def test_largest_inline_stub_render_pick_is_each_workload_s_largest_operation(picks):
    expected = {workload: (INLINE_STUB, operation) for workload, operation in LARGEST_INLINE_STUB.items()}
    assert render_pick_at(picks, 2) == expected


def test_most_operations_pick_is_each_workload_s_specification_with_the_most_operations(picks, pick_graphs):
    found = {workload: picks_of(picks, workload)[3] for workload in MOST_OPERATIONS_OF}
    shown = {
        workload: (isinstance(pick, SpecPick), pick.graph == pick_graphs[MOST_OPERATIONS_OF[workload]])
        for workload, pick in found.items()
    }
    assert shown == {"w-guru": (True, True), "w-big": (True, True)}


def test_largest_16k_list_pick_is_on_the_specification_with_the_most_operations_of_all(picks, pick_graphs):
    lists = [pick for pick in picks if isinstance(pick, ListPick)]
    assert [pick.graph == pick_graphs["big-carts.json"] for pick in lists] == [True]


@pytest.fixture(scope="module")
def shelf_picks(pick_graphs):
    """worst_case_picks with big-shelves.json, twelve operations, the specification with the most operations of all."""
    shelves = OpenApiAdapter().build(copy.deepcopy(SHELVES_DOCUMENT), SHELVES_NAME, SHELVES_SHA)
    return worst_case_picks({"w-guru": [pick_graphs["guru-desk.json"]], "w-big": [shelves]})


def test_largest_16k_list_ranks_the_k_largest_inline_stub_renders_in_descending_order(shelf_picks):
    rankings = [tuple(pick.ranking) for pick in shelf_picks if isinstance(pick, ListPick)]
    is_cut = len(SHELVES_BY_INLINE_STUB_SIZE) > K
    assert (is_cut, rankings) == (True, [SHELVES_BY_INLINE_STUB_SIZE[:K]])


def test_worst_case_steps_take_one_step_a_pick(by_workload, picks):
    assert (len(picks), len(worst_case_steps(by_workload))) == (WORST_CASE_STEPS, WORST_CASE_STEPS)


MESH_NAME = "big-mesh.json"
MESH_SHA = "8b9c0d1e2f3a4b5c8b9c0d1e2f3a4b5c8b9c0d1e2f3a4b5c8b9c0d1e2f3a4b5c"
MESH_COMPONENTS = 14


def mesh_component(number):
    """MeshNN, an object with one property referring to each other component."""
    others = (other for other in range(MESH_COMPONENTS) if other != number)
    properties = {f"to{other:02d}": {"$ref": f"#/components/schemas/Mesh{other:02d}"} for other in others}
    return {"type": "object", "properties": properties}


MESH_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Mesh Desk", "version": "1.0.0"},
    "paths": {"/mesh": {"post": answered("addMesh", requestBody=body_of("Mesh00"))}},
    "components": {"schemas": {f"Mesh{number:02d}": mesh_component(number) for number in range(MESH_COMPONENTS)}},
}

# big-mesh.json's reference sites: each component's to every other, and the request body's.
MESH_REFERENCE_SITES = MESH_COMPONENTS * (MESH_COMPONENTS - 1) + 1
# A search polynomial in the document resolves within this many references for big-mesh.json's one operation.
MESH_RESOLVE_BOUND = (MESH_REFERENCE_SITES + 1) ** 2


class SearchOutgrewTheDocument(Exception):
    """The pick search resolved more references than a search polynomial in the document does."""


def test_worst_case_picks_on_a_densely_shared_component_graph_resolve_polynomially_many_references(monkeypatch):
    mesh = OpenApiAdapter().build(copy.deepcopy(MESH_DOCUMENT), MESH_NAME, MESH_SHA)
    resolve = type(mesh).resolve
    resolved = [0]

    def counted(graph, pointer):
        resolved[0] += 1
        if resolved[0] > MESH_RESOLVE_BOUND:
            raise SearchOutgrewTheDocument(
                f"the worst-case pick search resolved over {MESH_RESOLVE_BOUND} references on {MESH_REFERENCE_SITES} sites"
            )
        return resolve(graph, pointer)

    monkeypatch.setattr(type(mesh), "resolve", counted)
    picks = worst_case_picks({"w-big": [mesh]})
    chain = [pick.found.operation for pick in picks if isinstance(pick, RenderPick) and pick.kind == CHAIN]
    assert chain == [f"{MESH_NAME}#/paths/~1mesh/post"]
