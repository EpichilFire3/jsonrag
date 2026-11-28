"""The fixture indexes the P3 agent tests read: each hand document of agent_fixtures.py built once per module through
the real adapter and OperationIndex, over the hash embedder and an embedding cache in its own temporary directory.
An index is only read by the tests, never changed.

Shared by the P3-agent task set tests (.epf3/spec/p3-agent-card.md, requirements 4, 15 and 16, Addendum 4 item 73).

The committed files these tests read are named by their path in the checkout (tests/p3_agent/agent_task_files.py): the
frozen task sets, phase 0's 40 tasks, P2's 116 request tasks and the corpus annotations. They are small committed files,
not the built corpus.

The hand task corpus is written once per session under a temporary root, laid out as the built corpus is: W-GURU,
W-BIG and W-REST, each with one specification beside its query files. A query is eligible as an agent task when every
one of its gold operations has a required non-path parameter or a request body, its kind is not field, its id is not
one of phase 0's or P2's, and every gold operation has a sendable render (its unexpanded render at most 131,072
o200k_base tokens). The sets need 75 + 100 = 175 tasks per workload, and the corpus holds exactly 175 eligible queries in
W-GURU and in W-BIG, so every eligible query is drawn and every ineligible one is observably absent:

- W-GURU (guru-shop.json): six named eligible queries, 169 fillers on PUT /orders (a request body), six named ineligible
  queries, and two more on PUT /orders whose ids are the first of phase 0's tasks and the first of P2's.
- W-BIG (big-store.json): three named eligible queries, 172 fillers on POST /checkout (a request body), five named
  ineligible queries. POST /archive's inline request body holds 140 properties described by 1,000 words of "hello" each
  (o200k_base reads each word as at least one token), so its render is over the line before any reference is expanded.
- W-REST (tmdb.json): one query on POST /lists (a request body), which no set may carry (Addendum 4 item 73).

postBulk (POST /bulk) holds a 7,000-word description: over P2's 6,000-token limit and over the 4k per-result budget, and
eligible, because P3 sets no token limit on the gold operation.

build_task_corpus also builds corpora of fillers only, at any count per workload, for the shortfall cases.
"""

import json
from types import SimpleNamespace

import pytest
from agent_fixtures import (
    ARCHIVE,
    ARCHIVE_NAME,
    ARCHIVE_SHA,
    KENNELS,
    KENNELS_NAME,
    KENNELS_SHA,
    ROOMS,
    ROOMS_NAME,
    ROOMS_SHA,
    build_index,
)
from agent_task_files import P2_TASK_FILE, PHASE_0_TASK_FILE
from corpus_files import write_rows

GURU_DOCUMENT_NAME = "guru-shop.json"
BIG_DOCUMENT_NAME = "big-store.json"
REST_DOCUMENT_NAME = "tmdb.json"
NO_SIZE_LIMIT_WORDS = 7_000
OVER_THE_LINE_WORDS = 140_000
ARCHIVE_PROPERTIES = 140
GURU_FILLERS = 169
BIG_FILLERS = 172


@pytest.fixture(scope="module")
def kennels_index(tmp_path_factory, make_hash_embedder):
    """The kennels document's index: three operations and the Kennel component."""
    return build_index(KENNELS, KENNELS_NAME, KENNELS_SHA, tmp_path_factory.mktemp("cache"), make_hash_embedder())


@pytest.fixture(scope="module")
def rooms_index(tmp_path_factory, make_hash_embedder):
    """The rooms document's index: eleven operations that all match "grooming room"."""
    return build_index(ROOMS, ROOMS_NAME, ROOMS_SHA, tmp_path_factory.mktemp("cache"), make_hash_embedder())


@pytest.fixture(scope="module")
def archive_index(tmp_path_factory, make_hash_embedder):
    """The kennels document with a 30,000-token unreferenced component: a specification over 30,000 tokens."""
    return build_index(ARCHIVE, ARCHIVE_NAME, ARCHIVE_SHA, tmp_path_factory.mktemp("cache"), make_hash_embedder())


def hello(words):
    """A text of the given number of words of "hello"."""
    return " ".join(["hello"] * words)


def build_operation(operation_id, *, parameters=None, body=None, description=None):
    """An operation answering 200, with the parameters, the request body schema and the description given, if any."""
    operation = {"operationId": operation_id, "responses": {"200": {"description": "ok"}}}
    if description is not None:
        operation["description"] = description
    if parameters is not None:
        operation["parameters"] = parameters
    if body is not None:
        operation["requestBody"] = {"content": {"application/json": {"schema": body}}}
    return operation


PATH_ID = {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}
OBJECT = {"type": "object"}
# POST /archive's request body, written inline (no reference to expand): 140 properties, each described by 1,000 words,
# so the unexpanded render holds at least 140,000 o200k_base tokens and no single string is long.
ARCHIVE_BODY = {
    "type": "object",
    "properties": {
        f"field{index}": {"type": "string", "description": hello(OVER_THE_LINE_WORDS // ARCHIVE_PROPERTIES)}
        for index in range(ARCHIVE_PROPERTIES)
    },
}

GURU_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand shop", "version": "1.0.0"},
    "paths": {
        "/orders": {
            "get": build_operation("listOrders", parameters=[{"$ref": "#/components/parameters/Limit"}]),
            "post": build_operation("createOrder", body={"$ref": "#/components/schemas/Order"}),
            "put": build_operation("replaceOrder", body=OBJECT),
        },
        "/orders/{id}": {"get": build_operation("getOrder", parameters=[PATH_ID])},
        "/search": {
            "get": build_operation(
                "searchOrders",
                parameters=[{"name": "q", "in": "query", "required": False, "schema": {"type": "string"}}],
            )
        },
        "/headers": {
            "get": build_operation(
                "readWithKey",
                parameters=[{"name": "X-Shop-Key", "in": "header", "required": True, "schema": {"type": "string"}}],
            )
        },
        "/regions": {
            "parameters": [{"name": "region", "in": "query", "required": True, "schema": {"type": "string"}}],
            "get": build_operation("listRegions"),
        },
        "/bulk": {"post": build_operation("postBulk", body=OBJECT, description=hello(NO_SIZE_LIMIT_WORDS))},
    },
    "components": {
        "parameters": {"Limit": {"name": "limit", "in": "query", "required": True, "schema": {"type": "integer"}}},
        "schemas": {"Order": {"type": "object", "properties": {"note": {"type": "string"}}}},
    },
}

BIG_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand store", "version": "1.0.0"},
    "paths": {
        "/carts": {"post": build_operation("createCart", body=OBJECT)},
        "/carts/{id}": {"get": build_operation("getCart", parameters=[PATH_ID])},
        "/carts/{id}/items": {"post": build_operation("addItem", parameters=[PATH_ID], body=OBJECT)},
        "/checkout": {"post": build_operation("checkout", body=OBJECT)},
        "/archive": {"post": build_operation("postArchive", body=ARCHIVE_BODY)},
    },
}

REST_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Hand lists", "version": "1.0.0"},
    "paths": {"/lists": {"post": build_operation("createList", body=OBJECT)}},
}

# (id, style, kind, gold operations) of each named query.
GURU_NAMED = [
    ("guru-hand-body", "llm", "op", [("POST", "/orders")]),
    ("guru-hand-ref-query", "human", "op", [("GET", "/orders")]),
    ("guru-hand-header", "llm", "op", [("GET", "/headers")]),
    ("guru-hand-path-level", "human", "op", [("GET", "/regions")]),
    ("guru-hand-no-size-limit", "llm", "op", [("POST", "/bulk")]),
    ("guru-hand-two-op", "llm", "two-op", [("POST", "/orders"), ("GET", "/orders")]),
    ("guru-hand-path-only", "llm", "op", [("GET", "/orders/{id}")]),
    ("guru-hand-optional-only", "human", "op", [("GET", "/search")]),
    ("guru-hand-field", "llm", "field", [("POST", "/orders")]),
    ("guru-hand-two-op-one-path-only", "human", "two-op", [("POST", "/orders"), ("GET", "/orders/{id}")]),
]
BIG_NAMED = [
    (
        "big-hand-three-op",
        "human",
        "three-op",
        [("POST", "/carts"), ("POST", "/carts/{id}/items"), ("POST", "/checkout")],
    ),
    ("big-hand-two-op", "llm", "two-op", [("POST", "/carts"), ("POST", "/checkout")]),
    ("big-hand-path-and-body", "llm", "op", [("POST", "/carts/{id}/items")]),
    ("big-hand-over-the-line", "llm", "op", [("POST", "/archive")]),
    (
        "big-hand-three-op-one-over-the-line",
        "human",
        "three-op",
        [("POST", "/carts"), ("POST", "/checkout"), ("POST", "/archive")],
    ),
    ("big-hand-path-only", "human", "op", [("GET", "/carts/{id}")]),
    ("big-hand-field", "llm", "field", [("POST", "/checkout")]),
    (
        "big-hand-three-op-one-path-only",
        "llm",
        "three-op",
        [("POST", "/carts"), ("POST", "/checkout"), ("GET", "/carts/{id}")],
    ),
]
# guru-hand-body's one gold operation has PUT /orders as its equivalent.
EQUIVALENTS = {"guru-hand-body": [[["PUT", "/orders"]]]}
REST_QUERY_ID = "rest-hand-0001"


def read_earlier_phase_ids():
    """The first of phase 0's task ids and the first of P2's request task query ids, from their committed files."""
    phase_0 = json.loads(PHASE_0_TASK_FILE.read_text(encoding="utf-8"))["tasks"][0]["id"]
    p2 = json.loads(P2_TASK_FILE.read_text(encoding="utf-8"))["tasks"][0]["query_id"]
    return phase_0, p2


def fillers(prefix, count, gold):
    """count eligible queries of kind op on the one gold operation given, alternating llm and human styles."""
    return [
        (f"{prefix}-{number:04d}", "llm" if number % 2 else "human", "op", [gold]) for number in range(1, count + 1)
    ]


def write_workload(root, workload, document_name, document, queries):
    """A workload directory holding the document and the query files of the queries given, each as
    (id, style, kind, gold operations)."""
    directory = root / workload
    directory.mkdir(parents=True, exist_ok=True)
    (directory / document_name).write_text(json.dumps(document), encoding="utf-8")
    write_rows(
        directory / "queries.jsonl",
        [
            {
                "id": query_id,
                "workload": workload,
                "doc": document_name,
                "style": style,
                "query": f"hand task {query_id}",
                "gold_ops": [[method, path] for method, path in gold],
                "gold_pointer": None,
            }
            for query_id, style, _, gold in queries
        ],
    )
    if workload == "w-rest":
        return
    write_rows(
        directory / "query_meta.jsonl",
        [{"id": query_id, "kind": kind, "persona": None, "author": "claude"} for query_id, _, kind, _ in queries],
    )
    write_rows(
        directory / "gold_equiv.jsonl",
        [{"id": query_id, "equiv": EQUIVALENTS.get(query_id, [[] for _ in gold])} for query_id, _, _, gold in queries],
    )
    write_rows(directory / "validation.jsonl", [])


def build_task_corpus(root, guru_fillers, big_fillers, named=True):
    """The hand task corpus at root: the three workloads, with guru_fillers W-GURU and big_fillers W-BIG filler queries,
    and the named queries (with the phase 0 and P2 ids) when named is true."""
    phase_0_id, p2_id = read_earlier_phase_ids()
    earlier = [(phase_0_id, "llm", "op", [("PUT", "/orders")]), (p2_id, "human", "op", [("PUT", "/orders")])]
    guru = [*(GURU_NAMED + earlier if named else []), *fillers("guru-fill", guru_fillers, ("PUT", "/orders"))]
    big = [*(BIG_NAMED if named else []), *fillers("big-fill", big_fillers, ("POST", "/checkout"))]
    write_workload(root, "w-guru", GURU_DOCUMENT_NAME, GURU_DOCUMENT, guru)
    write_workload(root, "w-big", BIG_DOCUMENT_NAME, BIG_DOCUMENT, big)
    rest = [(REST_QUERY_ID, "benchmark", "op", [("POST", "/lists")])]
    write_workload(root, "w-rest", REST_DOCUMENT_NAME, REST_DOCUMENT, rest)
    sample = {"docs": [{"doc": GURU_DOCUMENT_NAME, "quartile": 1}], "expansion_2026_11_11": {"docs": []}}
    (root / "w-guru" / "sample.json").write_text(json.dumps(sample), encoding="utf-8")
    return SimpleNamespace(root=root, phase_0_id=phase_0_id, p2_id=p2_id)


@pytest.fixture(scope="session")
def task_corpus(tmp_path_factory):
    """The hand task corpus with every named query: its root, and the phase 0 and P2 ids it holds."""
    return build_task_corpus(tmp_path_factory.mktemp("agent-task-corpus"), GURU_FILLERS, BIG_FILLERS)


@pytest.fixture(name="build_task_corpus", scope="session")
def build_task_corpus_fixture():
    """build_task_corpus, for tests: a hand task corpus at a root, with the filler counts given."""
    return build_task_corpus
