"""Shared by the P2-assembly tests (.spec/p2-assembly-card.md).

Stage 2a (Behaviour 7): a stand-in for the three model tokenizers. The DeepSeek v4.1 Flash, Gemma 4 31B and
gpt-oss-20b tokenizers load from Hugging Face by pinned revision, the external boundary the surface declares, so a
stage 2a test that must not reach the network gives Measurements this counter instead. It provides only
`count_others(text)`, the one call Measurements makes: a count per model name. The counts are fixed and above the
largest budget, 16,000 tokens, so a cell that took a model's count where o200k_base's belongs shows it. o200k_base
is not counted here.

read_table reads the stage's tables, which are tab-separated text with a header row first, one record per line and
a trailing newline; the table tests and the run tests both read them.

json_rows turns task rows into canonical JSON text, sorted, so two task lists compare by value and JSON type in any
order; the factual task tests and the 2b plan tests both compare task lists with it.

Factual tasks (Behaviour 14 and 15): the factual selection over the built corpus is made once per session, across the
xdist workers, because both files read it and making it reads every gold operation of W-GURU. Each specification a selected task names is
loaded once, the way the #60 request-task tests load one: the loader, named by its path relative to the W-GURU
workload, then the adapter.

Stage 2a's per-operation rows (Addendum 6, requirement 66): operation_row_grid builds hand-made OperationRow values
for the naming, p95 and stop tests. Each operation has a row under each of the three 2b policies (inline-stub,
pointers, budgeted-1k) for each of the six serialisations, round-tripping at the counts given and with no flag,
unless a case alters a row. The task operations are listOrders and deleteOrder of w-guru-orders.json;
build_operation_rows instead builds the rows of a given plan's own task operations, for the decision tests. checked_rows
builds the same grid as the plan's rows, (operation id, policy, serialisation, tokens, round-trip), the shape
plan_2b.check_rows and plan_2b.required_failures read.

LateAfterWBigClock is shared by the stage 2a runs that are given a W-BIG document beside a small W-GURU one: it notes
the step its limits hold at every reading and stands at 0 seconds until a W-BIG step is seen, then moves `late`
seconds at every reading, so a run stops within its first W-BIG renders instead of measuring a large document whole.

Stage 2a over a hand-written corpus (hand_stage_2a): the stop tests of stage 2a write a temporary corpus root of two
workloads, each document of which has one query naming its one operation as gold, and run stage 2a over some of its
documents under limits whose clock never moves but notes the steps they hold. hand_stage_2a gives build_corpus (the
root, the W-GURU documents and the W-BIG documents, each given as (name, document, method, path, query text)), run
(corpus, documents: the result and the steps held, in the order first seen), w_big_steps (the steps of W-BIG work among
those held), write_rows (one JSON Lines corpus file), the rows grid of a clean document (grid: (policy, serialisation)
under each of the three 2b policies, sorted) and the names of the stage 2a tables (tables, sorted). examples_document
is document D1 of the ticket #81 ledger (.spec/p2-assembly-card.md, Addendum 9 Behaviour 80): its one operation, GET /x,
holds a response example of 150 short members and no reference, so under deref-control, pointers and inline-stub its
minified render counts 935 o200k_base tokens and its unquoted render 637, a ratio of 0.681 under 0.75, and every other
serialisation is over 0.95 of minified. It is defined here once; a test deep-copies it before it hands it to an
adapter. pets_document is the clean one: GET /pets, whose 600-word description reads the same in every serialisation,
so no render of it has a ratio defect.

The gates (requirements 36 to 38, Addendum 8 requirement 72) send through OpenRouter in the recorded run; in a test they
send to a loopback stub only. The shared refuse_off_loopback (tests/conftest.py) refuses every IPv4 and IPv6
connection to an address other than this machine's loopback for one test, so a gate that ignored the stub's base URL
fails the test instead of reaching OpenRouter or Groq. The gate send, bridge check, dry run and record tests take it.

The gates' OpenRouter stand-in is the shared provider stub: openrouter_stub gives it, for one test, a standing answer
from each pinned model's provider, the pinned endpoints' listing beside a decoy (tests/p2_assembly/gate_stub.py) and a
credits balance. make_gate_endpoint builds the endpoint a gate sends through, bound for the stub, and
build_spent_cost_log a cost log that already holds spend; the gate send and dry run tests share it. The bridge check,
dry run, record and grading tests share phase 0's harness over the built corpus (phase_0); build_valid_reply, a reply
phase 0's grader accepts for one of its tasks, made by phase 0's own selftest through Phase0.build_gold_request with
Python's global random seeded (the selftest draws pattern strings from it) and restored; valid_bridge_replies and
build_bridge_contents, such replies for phase 0's 40 tasks; gate_inputs,
the committed plan_2b.json, each task operation's text and the inventory of every text the run may send, built from it
over the built corpus on first read and once for the session across the xdist workers (tests/build_once.py), so a test
that reads only the plan pays for neither; and list_record_files, the record files a gate wrote in its directory.

read_head is the commit this checkout is at (git rev-parse HEAD), which the recorded run's state names for a run it
resumes; the recorded run tests share it.
"""

import json
import random
import subprocess
from functools import cached_property
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import pytest
from build_once import build_once
from gate_stub import DEEPSEEK, REPLY_PROVIDER, answer_every_pinned_model, list_pinned_endpoints

from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.spend import CostLog, SpendCapReached
from p2_assembly.dry_run import build_inventory, list_convergence_candidates
from p2_assembly.factual_tasks import FactualTask, select_factual_tasks
from p2_assembly.operation_rows import OperationRow
from p2_assembly.phase_0 import Phase0, Phase0Task, load_phase_0
from p2_assembly.plan_2b import Cell, freeze_plan
from p2_assembly.prompts import TaskPrompts, render_task_texts
from p2_assembly.stage_limits import StageLimits
from p2_assembly.tasks import RequestTask

MODEL_COUNTS = {"deepseek-v4.1-flash": 50_001, "gemma-4-31b": 50_002, "gpt-oss-20b": 50_003}


class FixedModelCounter:
    """Counts any text as MODEL_COUNTS under the three model tokenizers."""

    def count_others(self, text: str) -> dict[str, int]:
        return dict(MODEL_COUNTS)


@pytest.fixture(scope="module")
def model_counter():
    """A counter for Measurements that reaches no network: every text counts as MODEL_COUNTS."""
    return FixedModelCounter()


def read_table(text):
    """A stage 2a table, tab-separated with a header row first and a trailing newline, as its header (a list of
    column names) and its records (one dict per line, by column name)."""
    header, *lines = text.removesuffix("\n").split("\n")
    columns = header.split("\t")
    return columns, [dict(zip(columns, line.split("\t"), strict=True)) for line in lines]


@pytest.fixture(name="read_table", scope="session")
def read_table_fixture():
    """read_table, for tests: a stage 2a table's header and records."""
    return read_table


def json_rows(rows):
    """Rows as canonical JSON text, sorted, so two task lists compare by value and JSON type, in any order."""
    return sorted(json.dumps(row, sort_keys=True) for row in rows)


@pytest.fixture(name="json_rows", scope="session")
def json_rows_fixture():
    """json_rows, for tests: task rows as sorted canonical JSON text."""
    return json_rows


FACTS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand facts", "version": "1.0.0"},
    "paths": {
        "/items": {
            "parameters": [
                {"name": "region", "in": "query", "schema": {"type": "string", "default": "eu", "enum": ["eu", "us"]}}
            ],
            "get": {
                "operationId": "listItems",
                "parameters": [{"$ref": "#/components/parameters/Limit"}],
                "responses": {"200": {"description": "ok"}},
            },
            "post": {
                "operationId": "createItem",
                "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Item"}}}},
                "responses": {"201": {"description": "created", "x-note": {"type": "opaque"}}},
            },
        },
        "/items/{id}": {
            "get": {
                "operationId": "getItem",
                "parameters": [
                    {"name": "id", "in": "path", "required": True, "schema": {"type": "integer", "minimum": 1}},
                    {"name": "verbose", "in": "query", "schema": {"type": "boolean", "default": False}},
                ],
                "responses": {"200": {"description": "ok"}},
            }
        },
        "/big": {
            "post": {
                "operationId": "postBig",
                "description": " ".join(["hello"] * 7000),
                "parameters": [{"name": "huge", "in": "query", "schema": {"type": "integer", "maximum": 5}}],
                "responses": {"200": {"description": "ok"}},
            }
        },
    },
    "components": {
        "parameters": {
            "Limit": {
                "name": "limit",
                "in": "query",
                "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 10},
            }
        },
        "schemas": {
            "Item": {
                "type": "object",
                "required": ["name"],
                "properties": {
                    "name": {"type": "string"},
                    "status": {"type": "string", "enum": ["new", "done"], "example": "new"},
                    "owner": {"$ref": "#/components/schemas/Owner"},
                },
            },
            "Owner": {
                "type": "object",
                "properties": {
                    "role": {"type": "string", "enum": ["admin", "user"]},
                    "age": {"type": "number"},
                    "gone": {"$ref": "#/components/schemas/Gone"},
                },
            },
        },
    },
}
OWNERS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand owners", "version": "1.0.0"},
    "paths": {
        "/owners": {
            "get": {
                "operationId": "listOwners",
                "parameters": [
                    {"name": "page", "in": "query", "schema": {"type": "integer", "maximum": 9, "default": 1}},
                    {"name": "sort", "in": "query", "schema": {"type": "string", "enum": ["asc", "desc"]}},
                ],
                "responses": {"200": {"description": "ok"}},
            }
        },
        "/owners/{id}": {
            "delete": {
                "operationId": "deleteOwner",
                "parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"204": {"description": "gone"}},
            }
        },
    },
}


@pytest.fixture(scope="session")
def factual_corpus(tmp_path_factory):
    """The hand corpus the factual task tests select from: W-GURU holds two documents of six operations, one query naming
    each (so every operation is a gold operation) and one operation over the 6,000-token limit. The first document holds
    path-level and own parameters, a parameter given as a $ref, a request body whose schema is a $ref to a schema that
    holds a $ref (depths 0, 1 and 2), strings, numbers and a boolean as defaults, enums, bounds and a required property,
    a $ref that names nothing, and example and x- values no fact is read from; the second has one enum the first's enum questions may draw a false
    value from."""
    operations = [
        ("guru-facts.json", FACTS_DOCUMENT, "GET", "/items"),
        ("guru-facts.json", FACTS_DOCUMENT, "POST", "/items"),
        ("guru-facts.json", FACTS_DOCUMENT, "GET", "/items/{id}"),
        ("guru-facts.json", FACTS_DOCUMENT, "POST", "/big"),
        ("guru-owners.json", OWNERS_DOCUMENT, "GET", "/owners"),
        ("guru-owners.json", OWNERS_DOCUMENT, "DELETE", "/owners/{id}"),
    ]
    documents = [(name, document, method, path, f"call {method} {path}") for name, document, method, path in operations]
    return build_hand_corpus(tmp_path_factory.mktemp("factual-corpus"), documents, [])


@pytest.fixture(scope="session")
def factual_selection(factual_corpus):
    """The factual tasks the generator selects from the hand corpus."""
    return select_factual_tasks(factual_corpus)


@pytest.fixture(scope="session")
def factual_documents(factual_selection, factual_corpus, build_loaded):
    """Every specification a selected factual task names, loaded and built, by document name."""
    workload = factual_corpus / "w-guru"
    return {
        name: build_loaded(workload, name, OpenApiAdapter(root=workload))
        for name in sorted({task.doc for task in factual_selection.tasks})
    }


ROW_POLICIES = ("inline-stub", "pointers", "budgeted-1k")
ROW_SERIALISATIONS = ("pretty", "minified", "unquoted", "ts-like", "yaml", "flat-paths")
ROWS_DOCUMENT = "w-guru-orders.json"
ROWS_LIST_ORDERS = "listOrders"
ROWS_DELETE_ORDER = "deleteOrder"
ROWS_TASK_OPERATIONS = frozenset({(ROWS_DOCUMENT, ROWS_LIST_ORDERS), (ROWS_DOCUMENT, ROWS_DELETE_ORDER)})


def every_policy(tokens):
    """Counts per serialisation, the same under each of the three 2b policies."""
    return {policy: tokens for policy in ROW_POLICIES}


def operation_rows(document, operation, tokens, changes=None):
    """The 18 rows of one operation: every serialisation under the three 2b policies, round-tripping with the count
    tokens[policy][serialisation] and no flag, with each (policy, serialisation) row in changes altered by the fields
    given."""
    changes = changes or {}
    return [
        OperationRow(document, operation, policy, serialisation, tokens[policy][serialisation], True, None)._replace(
            **changes.get((policy, serialisation), {})
        )
        for policy in ROW_POLICIES
        for serialisation in ROW_SERIALISATIONS
    ]


def task_rows(tokens, changes=None, others=()):
    """The rows of the two task operations at the same counts per serialisation under every policy, with changes
    made to deleteOrder's rows, then the rows of each other operation in others, given as (document, operation,
    counts per serialisation, changes)."""
    return [
        *operation_rows(ROWS_DOCUMENT, ROWS_LIST_ORDERS, every_policy(tokens)),
        *operation_rows(ROWS_DOCUMENT, ROWS_DELETE_ORDER, every_policy(tokens), changes),
        *(
            row
            for document, operation, other_tokens, other_changes in others
            for row in operation_rows(document, operation, every_policy(other_tokens), other_changes)
        ),
    ]


def build_operation_rows(plan, tokens, changes=None, changed=None, leave_out=None, others=()):
    """Stage 2a's rows of every task operation of the plan, keyed (task.doc, task.operation) for a request and a
    factual task alike, at the counts tokens[policy][serialisation], with changes made to the rows of the first
    `changed` task operations (all when None), the rows of the cell leave_out left out, then the rows of each
    (document, operation, counts per policy and serialisation) in others."""
    operations = [(task.doc, task.operation) for task in [*plan.request_tasks, *plan.factual_tasks]]
    rows = [
        row
        for index, (document, operation) in enumerate(operations)
        for row in operation_rows(document, operation, tokens, changes if changed is None or index < changed else None)
    ]
    rows += [row for document, operation, counts in others for row in operation_rows(document, operation, counts)]
    return [row for row in rows if Cell(row.policy, row.serialisation) != leave_out]


CHECKED_TOKENS = {"pretty": 900, "minified": 400, "unquoted": 380, "ts-like": 455, "yaml": 382, "flat-paths": 617}


def checked_rows(operation, changes=None):
    """The plan's rows of one operation, (operation id, policy, serialisation, tokens, round-trip), under the three 2b
    policies, every serialisation round-tripping at CHECKED_TOKENS, with each (policy, serialisation) row in changes
    given as its (tokens, round-trip) instead."""
    changes = changes or {}
    return [
        (operation, policy, serialisation, *changes.get((policy, serialisation), (tokens, True)))
        for policy in ROW_POLICIES
        for serialisation, tokens in CHECKED_TOKENS.items()
    ]


@pytest.fixture(name="operation_row_grid", scope="session")
def operation_row_grid_fixture():
    """The row builders, for tests: operation_rows, every_policy and task_rows, with the task operations they use;
    build_operation_rows, the rows of a plan's own task operations; and checked_rows, the plan's rows of one
    operation."""
    return SimpleNamespace(
        operation_rows=operation_rows,
        every_policy=every_policy,
        task_rows=task_rows,
        build_operation_rows=build_operation_rows,
        checked_rows=checked_rows,
        document=ROWS_DOCUMENT,
        list_orders=ROWS_LIST_ORDERS,
        delete_order=ROWS_DELETE_ORDER,
        task_operations=ROWS_TASK_OPERATIONS,
    )


class LateAfterWBigClock:
    """A clock that notes the step its limits hold at every reading, in the order first seen, and reads 0 seconds
    until a W-BIG step has been seen; from then on it moves `late` seconds at every reading. `limits` is set once the
    limits it serves are built."""

    def __init__(self, late: float) -> None:
        self.now = 0.0
        self.late = late
        self.limits: StageLimits | None = None
        self.steps: list[str] = []

    def __call__(self) -> float:
        held = self.limits.stage if self.limits is not None else ""
        self.steps += [held] if held and held not in self.steps else []
        self.now += self.late if any(step.startswith("2a w-big/") for step in self.steps) else 0.0
        return self.now


@pytest.fixture(name="late_after_w_big_clock", scope="session")
def late_after_w_big_clock_fixture():
    """LateAfterWBigClock, for module fixtures: call it with the seconds to move once a W-BIG step is seen."""
    return LateAfterWBigClock


EXAMPLES_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "t", "version": "1"},
    "paths": {
        "/x": {
            "get": {
                "operationId": "getX",
                "responses": {
                    "200": {
                        "description": "ok",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "example": {f"k{index}": f"v{index}" for index in range(150)},
                                }
                            }
                        },
                    }
                },
            }
        }
    },
}

def build_pets_document(description=None):
    """A document of one small operation, listPets (GET /pets), with the operation description given, if any."""
    operation = {
        "operationId": "listPets",
        "summary": "List pets",
        "responses": {
            "200": {
                "description": "The pets",
                "content": {"application/json": {"schema": {"type": "array", "items": {"type": "string"}}}},
            }
        },
    }
    described = {"description": description, **operation} if description is not None else operation
    return {
        "openapi": "3.0.3",
        "info": {"title": "Hand pets", "version": "1.0.0"},
        "paths": {"/pets": {"get": described}},
    }


PETS_DOCUMENT = build_pets_document(" ".join(["hello"] * 600))
HAND_STAGE_2A_TABLES = [
    "stage_2a_cells",
    "stage_2a_document_p95",
    "stage_2a_excluded",
    "stage_2a_fields",
    "stage_2a_list_cost",
    "stage_2a_reachability",
    "stage_2a_shares",
    "stage_2a_status",
]
HAND_RARE_POLL = 3600.0


@pytest.fixture(name="examples_document", scope="session")
def examples_document_fixture():
    """Document D1, the one operation of which holds a response example of 150 short members (not to be altered: a test
    deep-copies it before it hands it to an adapter)."""
    return EXAMPLES_DOCUMENT


@pytest.fixture(name="pets_document", scope="session")
def pets_document_fixture():
    """A clean document, one operation GET /pets whose 600-word description reads the same in every serialisation, so
    no render of it has a ratio defect (not to be altered: a test deep-copies it before it hands it to an adapter)."""
    return PETS_DOCUMENT


@pytest.fixture(name="build_pets_document", scope="session")
def build_pets_document_fixture():
    """build_pets_document, for tests: the pets document with the operation description given, if any (a new one at
    each call, so a test may alter it)."""
    return build_pets_document


def write_rows(path, rows):
    """One JSON Lines corpus file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def write_hand_workload(root, workload, prefix, documents):
    """A workload of the documents given, each as (name, document, method, path, query text), with one query per document
    (ids prefix-0001, prefix-0002, ... in the order given) naming the operation GET path of the document as gold. A
    document given as a str is written as it is, one given as a mapping as JSON."""
    directory = root / workload
    directory.mkdir(parents=True, exist_ok=True)
    for name, document, *_ in documents:
        text = document if isinstance(document, str) else json.dumps(document) + "\n"
        (directory / name).write_text(text, encoding="utf-8")
    queries = [(f"{prefix}-{number:04d}", each) for number, each in enumerate(documents, start=1)]
    write_rows(
        directory / "queries.jsonl",
        [
            {
                "id": query_id,
                "workload": workload,
                "doc": name,
                "style": "llm",
                "query": text,
                "gold_ops": [[method, path]],
                "gold_pointer": None,
            }
            for query_id, (name, _, method, path, text) in queries
        ],
    )
    write_rows(
        directory / "query_meta.jsonl",
        [{"id": query_id, "kind": "llm", "persona": "developer", "author": None} for query_id, _ in queries],
    )
    write_rows(directory / "gold_equiv.jsonl", [{"id": query_id, "equiv": [[]]} for query_id, _ in queries])


def build_hand_corpus(root, guru_documents, big_documents):
    """The hand-written corpus root: W-GURU and W-BIG, each holding only the files its queries need to load
    (queries.jsonl, query_meta.jsonl, gold_equiv.jsonl, and sample.json for W-GURU, which lists every W-GURU document
    with quartile 1)."""
    write_hand_workload(root, "w-guru", "guru", guru_documents)
    write_hand_workload(root, "w-big", "big", big_documents)
    sample = {
        "docs": [{"doc": name, "quartile": 1} for name, *_ in guru_documents],
        "expansion_2026_11_11": {"docs": []},
    }
    (root / "w-guru" / "sample.json").write_text(json.dumps(sample), encoding="utf-8")
    return root


def run_hand_stage_2a(corpus, documents, embedder_class, cache):
    """Run stage 2a over the documents given of a hand corpus, with no plan and a clock that never moves; the result and
    the steps its limits held, in the order first seen. Counts under FixedModelCounter and embeds with embedder_class
    into the cache directory given, so no tokenizer and no model is loaded and no vector reaches the user's cache."""
    from p2_assembly.stage_2a import run_stage_2a

    clock = LateAfterWBigClock(0.0)
    limits = StageLimits(budget_seconds=3600.0, stall_seconds=1_000_000_000.0, clock=clock, poll_seconds=HAND_RARE_POLL)
    clock.limits = limits
    reported = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("p2_assembly.stage_2a.TokenizerCounter", FixedModelCounter)
        patch.setattr("p2_assembly.list_cost.LocalEmbedder", embedder_class)
        patch.setattr("p2_assembly.list_cost.read_embedding_cache", lambda: cache)
        result = run_stage_2a(documents=documents, limits=limits, report=reported.append, root=corpus)
    return result, clock.steps


def list_w_big_steps(steps):
    """The steps of W-BIG work among those held."""
    return [step for step in steps if step.startswith("2a w-big/")]


@pytest.fixture(name="hand_stage_2a", scope="session")
def hand_stage_2a_fixture(make_hash_embedder, tmp_path_factory):
    """The stage 2a run machinery over a hand-written corpus: build_corpus, run, w_big_steps, write_rows, the rows grid of
    a clean document (grid) and the stage 2a table names (tables). A run counts under FixedModelCounter and embeds with
    the hash embedder into a temporary cache."""
    cache = tmp_path_factory.mktemp("hand-embedding-cache")
    return SimpleNamespace(
        build_corpus=build_hand_corpus,
        run=lambda corpus, documents: run_hand_stage_2a(corpus, documents, make_hash_embedder, cache),
        w_big_steps=list_w_big_steps,
        write_rows=write_rows,
        grid=sorted(product(ROW_POLICIES, ROW_SERIALISATIONS)),
        tables=HAND_STAGE_2A_TABLES,
    )


GURU_PETS = "guru-pets.json"
BIG_PETS = "big-pets.json"
PETS_OPERATION = f"{GURU_PETS}#/paths/~1pets/get"
PETS_GOLD_FIELD = "/paths/~1pets/get/responses/200/description"
PETS_TASK = Phase0Task("guru-0001", GURU_PETS, ("GET", "/pets"), "list the pets")
HAND_REQUEST_TASKS = tuple(
    RequestTask(f"guru-000{number}", GURU_PETS, PETS_OPERATION, "llm", 1, 900) for number in (1, 2, 3)
)
# Three factual tasks, one per kind of answer the grader compares: an integer, a string with a letter whose case can
# change, and a boolean. Their pointers name nodes a pets-like document would hold; the plan's renders read the operation.
HAND_FACTUAL_TASKS = tuple(
    FactualTask(
        GURU_PETS,
        PETS_OPERATION,
        kind,
        f"/parameters/0/schema/{kind}",
        f"/paths/~1pets/get/{kind}",
        None,
        0,
        answer,
        question,
    )
    for kind, answer, question in (
        ("minimum", 7, "what is the declared minimum of limit?"),
        ("default", "Cat", "what is the declared default of kind?"),
        ("required", True, "is the property limit required?"),
    )
)


@pytest.fixture(scope="session")
def pets_corpus(tmp_path_factory, pets_document):
    """The hand corpus whose W-GURU holds the pets document, three queries (guru-0001 to guru-0003, the request tasks of
    the hand plan) naming GET /pets, the first a field-level query whose gold pointer is PETS_GOLD_FIELD, and whose
    W-BIG holds it too."""
    root = build_hand_corpus(
        tmp_path_factory.mktemp("pets-corpus"),
        [(GURU_PETS, pets_document, "GET", "/pets", f"list the pets {number}") for number in (1, 2, 3)],
        [(BIG_PETS, pets_document, "GET", "/pets", "list the pets")],
    )
    queries = root / "w-guru" / "queries.jsonl"
    rows = [json.loads(line) for line in queries.read_text(encoding="utf-8").splitlines()]
    rows[0]["gold_pointer"] = PETS_GOLD_FIELD
    write_rows(queries, rows)
    return root


@pytest.fixture(scope="session")
def hand_plan(pets_corpus):
    """The 2b plan frozen over the pets corpus: HAND_REQUEST_TASKS and HAND_FACTUAL_TASKS, all on GET /pets."""
    return freeze_plan(pets_corpus, list(HAND_REQUEST_TASKS), list(HAND_FACTUAL_TASKS))


@pytest.fixture(scope="module")
def cheap_preflight(model_counter, make_hash_embedder, tmp_path_factory):
    """For a module: a preflight or a rehearsal over the hand plan loads phase 0's harness with its one task (the harness
    the preflight and the recorded run load for themselves), skips phase 0's own check that its 40 prompts count as
    recorded (it reads the 40 real tasks' documents), counts every text as the harness's model_counter does under the
    three models' tokenizers, and embeds with the hash embedder into a temporary cache, so no tokenizer and no model is
    loaded."""
    cache = tmp_path_factory.mktemp("embedding-cache")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("p2_assembly.preflight.load_phase_0", load_hand_phase_0)
        patch.setattr("p2_assembly.recorded_run.load_phase_0", load_hand_phase_0)
        patch.setattr("p2_assembly.preflight.check_input_tokens", lambda phase_0: [])
        patch.setattr("p2_assembly.preflight.TokenizerCounter", lambda: model_counter)
        patch.setattr("p2_assembly.stage_2a.TokenizerCounter", lambda: model_counter)
        patch.setattr("p2_assembly.recorded_run.TokenizerCounter", lambda: model_counter)
        patch.setattr("p2_assembly.list_cost.LocalEmbedder", make_hash_embedder)
        patch.setattr("p2_assembly.list_cost.read_embedding_cache", lambda: cache)
        yield


@pytest.fixture(scope="session")
def pets_bridge_replies(hand_phase_0):
    """The contents the stub answers the bridge check with, for the one task phase 0's harness holds over the pets corpus:
    a reply its grader accepts, by the task's user turn."""
    return {hand_phase_0.build_user_text(PETS_TASK): build_valid_reply(hand_phase_0, PETS_TASK)}


@pytest.fixture(scope="session")
def hand_inventory(pets_corpus, hand_plan, hand_phase_0):
    """Every call the hand plan may send, rendered as the recorded run renders its inventory."""
    cells = [*hand_plan.cells, *list_convergence_candidates(hand_plan)]
    texts = render_task_texts(pets_corpus, (*hand_plan.request_tasks, *hand_plan.factual_tasks), cells)
    return build_inventory(hand_plan, TaskPrompts(pets_corpus, hand_phase_0), texts, hand_phase_0)


class HandPhase0(Phase0):
    """Phase 0's harness with its 40 tasks replaced by one, the pets query PETS_TASK."""

    def read_tasks(self):
        return [PETS_TASK]


def load_hand_phase_0(corpus):
    """Phase 0's own harness (its grader, prompt and render) over corpus, holding one task; it reads the corpus it is
    pointed at, so no real document is read. A subclass, not a patch of Phase0, so that no other test sees one task."""
    return HandPhase0(*load_phase_0(corpus))


@pytest.fixture(scope="session")
def hand_phase_0(pets_corpus):
    """Phase 0's own harness over the pets corpus, its 40 tasks replaced by one, the pets query PETS_TASK."""
    return load_hand_phase_0(pets_corpus)


CHECKOUT = Path(__file__).resolve().parents[2]
COMMITTED_PLAN = CHECKOUT / "experiments" / "phase_2" / "P2-assembly" / "plan_2b.json"
GATE_API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
HARD_CAP = 3.0
GATE_SEED = 20261109


@pytest.fixture
def openrouter_stub(provider_stub):
    """The provider stub standing in for OpenRouter for the three pinned models, for one test: each model's chat
    requests answered by its pinned provider (UNSCRIPTED_CONTENT, 3 output tokens, no cost), each pinned endpoint
    listed at no cost after the decoy, and a standing balance of USD 10."""
    answer_every_pinned_model(provider_stub)
    list_pinned_endpoints(provider_stub, 0.0, 0.0)
    provider_stub.answer_credits_always(10.0, 0.0)
    return provider_stub


def build_spent_cost_log(path, logged):
    """A cost log at path, capped at USD 3.00, that already holds one paid DeepSeek call of logged dollars. The append
    that brings the logged total to the cap writes its row and then raises SpendCapReached
    (tests/remote/test_spend_control.py), so that stop is the arrangement here, not the behaviour under test."""
    log = CostLog(path, hard_cap=HARD_CAP)
    try:
        log.append(logged, False, model=DEEPSEEK, provider=REPLY_PROVIDER[DEEPSEEK])
    except SpendCapReached:
        return log
    return log


@pytest.fixture(name="build_spent_cost_log", scope="session")
def build_spent_cost_log_fixture():
    """build_spent_cost_log, for tests: a cost log already holding logged dollars of spend."""
    return build_spent_cost_log


def read_head():
    """The commit this checkout is at, which a recorded run's state names as the commit it began at."""
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=CHECKOUT, capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture(name="read_head", scope="session")
def read_head_fixture():
    """read_head, for tests: the commit this checkout is at."""
    return read_head


def list_record_files(directory):
    """The files directly in a gate's directory, by name: the gates' records (each gate writes its record as a file
    in the directory it is given, dry_run.json, bridge_check.json or preflight.json, and keeps its reply cache in a
    subdirectory of its own)."""
    return sorted(path for path in directory.iterdir() if path.is_file())


@pytest.fixture(name="list_record_files", scope="session")
def list_record_files_fixture():
    """list_record_files, for tests: the record files a gate wrote in its directory."""
    return list_record_files


# The gate fixtures import the gate modules when first used, so a gate module that fails to import fails the gate tests
# that take them and leaves the rest of the directory's collection alone.


@pytest.fixture(name="make_gate_endpoint", scope="session")
def make_gate_endpoint_fixture():
    """Build the endpoint a gate sends through: an open workload's client factory over the cost log given, bound for
    the stub given, with a zero backoff base."""
    from jsonrag_eval.clients import ClientFactory
    from p2_assembly.gates import Endpoint

    def make_gate_endpoint(stub, cost_log):
        return Endpoint(
            factory=ClientFactory(OPEN_WORKLOAD, cost_log), api_key=GATE_API_KEY, base_url=stub.base_url, backoff=0.0
        )

    return make_gate_endpoint


@pytest.fixture(scope="session")
def phase_0(corpus_root):
    """Phase 0's harness, with the built corpus as its corpus."""
    from p2_assembly.phase_0 import load_phase_0

    return load_phase_0(corpus_root)


def build_valid_reply(phase_0, task):
    """A reply phase 0's grader accepts for task: the request phase 0's selftest builds for the task's gold operation,
    as JSON. The selftest draws from Python's global random, so it is seeded first and its state restored after."""
    state = random.getstate()
    random.seed(GATE_SEED)
    try:
        request = phase_0.build_gold_request(task)
    finally:
        random.setstate(state)
    return json.dumps(request)


@pytest.fixture(name="build_valid_reply", scope="session")
def build_valid_reply_fixture():
    """build_valid_reply, for tests: a reply phase 0's grader accepts for a phase 0 task, given phase 0's harness."""
    return build_valid_reply


@pytest.fixture(scope="session")
def valid_bridge_replies(phase_0):
    """Phase 0's 40 tasks in its file order, each with a reply phase 0's grader accepts, as (task, reply)."""
    return [(task, build_valid_reply(phase_0, task)) for task in phase_0.read_tasks()]


@pytest.fixture(scope="session")
def build_bridge_contents(phase_0, valid_bridge_replies):
    """Build the contents the stub answers the bridge check with: a valid reply for the first `valid` of phase 0's
    tasks in its file order, by the task's user turn. The stub answers every other task with UNSCRIPTED_CONTENT,
    which phase 0's grader grades invalid."""

    def build_bridge_contents(valid):
        return {phase_0.build_user_text(task): reply for task, reply in valid_bridge_replies[:valid]}

    return build_bridge_contents


class GateInputs:
    """The committed plan, read at once, and the texts and inventory built over the built corpus the first time a test
    reads them: a test of the plan alone pays for neither. The two are made once across the xdist workers."""

    def __init__(self, corpus_root, phase_0, tmp_path_factory):
        from p2_assembly.plan_2b import read_plan

        self.plan = read_plan(COMMITTED_PLAN)
        self._corpus_root = corpus_root
        self._phase_0 = phase_0
        self._tmp_path_factory = tmp_path_factory

    @cached_property
    def texts(self):
        """Each task operation's text under the plan's cells and the convergence candidates."""
        from p2_assembly.dry_run import list_convergence_candidates
        from p2_assembly.prompts import render_task_texts

        plan = self.plan
        return build_once(
            self._tmp_path_factory,
            "p2-gate-texts",
            lambda: render_task_texts(
                self._corpus_root,
                [*plan.request_tasks, *plan.factual_tasks],
                [*plan.cells, *list_convergence_candidates(plan)],
            ),
        )

    @cached_property
    def inventory(self):
        """The inventory of every text the run may send."""
        from p2_assembly.dry_run import build_inventory
        from p2_assembly.prompts import TaskPrompts

        return build_once(
            self._tmp_path_factory,
            "p2-gate-inventory",
            lambda: build_inventory(
                self.plan, TaskPrompts(self._corpus_root, self._phase_0), self.texts, self._phase_0
            ),
        )


@pytest.fixture(scope="session")
def gate_inputs(corpus_root, phase_0, tmp_path_factory):
    """The committed plan, each task operation's text under the plan's cells and the convergence candidates, and the
    inventory of every text the run may send, built over the built corpus (the texts and the inventory on first read)."""
    return GateInputs(corpus_root, phase_0, tmp_path_factory)


# Stage 2b (Behaviour 17, Addendum requirements 45, 52, 64 and 70) runs every task of a plan through every cell on every
# pinned model. A run over the whole committed plan sends thousands of requests, so the run tests use two tasks: the
# committed plan with its request tasks, factual tasks and render hashes cut to one request task (by its index in the
# committed list) and the first factual task, read back through plan_2b.read_plan, with its inventory built over the
# built corpus as gate_inputs builds the whole plan's. Each two-task plan is built once for the session.


@pytest.fixture(name="build_stage_inputs", scope="session")
def build_stage_inputs_fixture(corpus_root, phase_0, gate_inputs, tmp_path_factory):
    """Build the two-task plan and its inventory: the committed plan's request task at the index given and its first
    factual task. `path` is the plan file the plan was read from, for a reader that takes the frozen plan's path."""
    from p2_assembly.dry_run import build_inventory, list_convergence_candidates
    from p2_assembly.factual_tasks import derive_task_id
    from p2_assembly.plan_2b import read_plan
    from p2_assembly.prompts import TaskPrompts, render_task_texts

    committed = json.loads(COMMITTED_PLAN.read_text(encoding="utf-8"))
    built = {}

    def build_stage_inputs(request_index):
        if request_index in built:
            return built[request_index]
        requests = slice(request_index, request_index + 1)
        factuals = slice(0, 1)
        kept = {
            derive_task_id(task)
            for task in [*gate_inputs.plan.request_tasks[requests], *gate_inputs.plan.factual_tasks[factuals]]
        }
        narrowed = {
            **committed,
            "request_tasks": committed["request_tasks"][requests],
            "factual_tasks": committed["factual_tasks"][factuals],
            "render_hashes": {task: hashes for task, hashes in committed["render_hashes"].items() if task in kept},
        }
        path = tmp_path_factory.mktemp("plan") / "plan_2b.json"
        path.write_text(json.dumps(narrowed), encoding="utf-8")
        plan = read_plan(path)
        texts = render_task_texts(
            corpus_root,
            [*plan.request_tasks, *plan.factual_tasks],
            [*plan.cells, *list_convergence_candidates(plan)],
        )
        inventory = build_inventory(plan, TaskPrompts(corpus_root, phase_0), texts, phase_0)
        built[request_index] = SimpleNamespace(plan=plan, inventory=inventory, path=path)
        return built[request_index]

    return build_stage_inputs


@pytest.fixture
def run_stage(tmp_path, openrouter_stub, make_gate_endpoint, build_stage_inputs):
    """Run stage 2b bound for the stub in tmp_path / "run", which holds the gate records given (both passed unless a test
    says otherwise), over the cost log given or a new one at tmp_path / "costs.tsv" capped at USD 3.00. Each call builds
    its endpoint and cost log anew, as a second process would; the plan is the two-task plan with request task 0 unless
    a test gives other inputs, and the clock reads 0 seconds unless a test gives its own, so neither the ceiling nor the
    stall rule stops a run that does not mean to test them. The stage's progress lines are discarded.

    `run`, when a test gives one, runs in the directory instead of stage 2b, over the same endpoint, inputs, cost log,
    clock and stall time: it is called as run(endpoint, inputs, directory, cost_log, clock, stall_seconds) and its
    result returned. The convergence cell's run and decide_run go through it; gates={} records no gate."""
    from stage_stub import PASSED_GATES, STALL_SECONDS, write_gate_records

    from p2_assembly.stage_2b import run_stage_2b

    def run_six_cell_stage(endpoint, stage, directory, log, clock, stall_seconds):
        return run_stage_2b(
            endpoint,
            stage.plan,
            stage.inventory,
            directory,
            log,
            clock=clock,
            stall_seconds=stall_seconds,
            report=lambda _line: None,
        )

    def run_stage(
        inputs=None,
        gates=PASSED_GATES,
        clock=lambda: 0.0,
        stall_seconds=STALL_SECONDS,
        cost_log=None,
        run=run_six_cell_stage,
    ):
        stage = inputs if inputs is not None else build_stage_inputs(0)
        directory = tmp_path / "run"
        directory.mkdir(exist_ok=True)
        write_gate_records(directory, gates)
        log = cost_log if cost_log is not None else CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
        return run(make_gate_endpoint(openrouter_stub, log), stage, directory, log, clock, stall_seconds)

    return run_stage


# The decision rule and the verdict (Behaviour 20 and 23 to 30a) read graded rows built by hand
# (tests/p2_assembly/decision_stub.py); each row's kind is the kind the committed plan's own calls carry.


@pytest.fixture(scope="session")
def read_row_kinds(hand_plan):
    """The kind a graded row carries for a request task and for a factual task, as `request` and `factual`, read from
    the hand plan's own calls. A call's kind comes from its task alone, so the calls are listed over an inventory
    of one empty message list per task, not the texts built over the corpus."""
    from p2_assembly.dry_run import Inventory
    from p2_assembly.factual_tasks import derive_task_id
    from p2_assembly.stage_2b import list_calls

    plan = hand_plan
    tasks = [*plan.request_tasks, *plan.factual_tasks]
    inventory = Inventory({(derive_task_id(task), plan.cells[0]): () for task in tasks}, {}, [])
    kind_of = {call.task: call.kind for call in list_calls(plan, inventory)}
    return SimpleNamespace(
        request=kind_of[derive_task_id(plan.request_tasks[0])],
        factual=kind_of[derive_task_id(plan.factual_tasks[0])],
    )


@pytest.fixture(scope="session")
def render_case(read_row_kinds, operation_row_grid):
    """Render the verdict of a six-cell run (tests/p2_assembly/verdict_stub.py, build_inputs), complete unless a state
    is given: the graded rows carry the effects given, and every other input is the verdict stub's default unless a
    keyword of build_inputs gives it (plan, tokens, changes, repeats, identical, documents, state, reason,
    convergence)."""
    from verdict_stub import build_inputs

    from p2_assembly.verdict import render_verdict

    def render_case(effects=None, **case):
        return render_verdict(
            build_inputs(read_row_kinds, operation_row_grid.build_operation_rows, effects or {}, **case)
        )

    return render_case
