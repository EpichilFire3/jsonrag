"""Scratch runs of the card through its one entry point, run_card, from a TOML configuration, with the
embedding re-check pointed at the loopback provider stub (ticket #31, criteria 1 to 5, 8 to 13 and 16;
.spec/p1-retrieval-build.md, Behaviour 9 to 13, Failure 18, 19 and 21, Data flow steps 1 to 9).

Each run reads a hand-written corpus under a temporary root, which the run finds through p1_retrieval.run.CORPUS,
narrowed by the configuration's [scratch] table to a slice chosen here from the corpus files themselves: the four
W-GURU documents with the fewest operations above 10 (so every chosen query is in the card's decision set, Addendum 1
D; the corpus holds four, of 11 to 14 operations), the W-REST document with the fewest operations, the W-SOC domain
with the fewest operations among those holding two or more service files, no W-BIG document, three queries per
document, and seven grid cells over three index builds, the control cell and operation + full + dense among them. An
operation is /paths/<path>/<method> for the eight HTTP methods, a path key starting with x- being an extension (R13 a,
R17 f). The corpus is the shape of the built one, in miniature: W-GURU's and W-BIG's four query files and sample.json,
W-REST's queries and document, and W-SOC's domain of two service files with gold_ops_resolved.jsonl.

Four runs share one temporary embedding cache, in order: the normal run (cold); the projection run,
whose stub prices the first re-check reply at USD 2.40 and every later one at 0, so the logged total is
2.40, under the card's USD 2.50 cap, while the dry run's logged cost per token projects 2.40 x (dry +
rest) / dry, over the cap whenever the re-check after the dry run holds at least 1/24 of the dry run's
tokens; and the failing run, whose stub answers every attempt of the first re-check batch it receives
503, past the evaluation package's five attempts (tests/remote/test_remote_retries.py). The projection
and failing runs name their own re-check revision, which the cache key carries, so their re-check
requests reach the stub while every bge-small vector comes from the cache the normal run filled. With
no W-BIG document in the slice, the projection without W-BIG is the whole projection.

A fourth run, the cap run, follows the projection run and names the projection run's re-check revision.
The projection run stopped after its dry run, so the cache holds exactly the dry run's re-check vectors:
the cap run's dry run has nothing to send and projects the rest at the configured list price, far under
the cap, and the re-check goes on. Its stub prices the first re-check reply it sends at USD 2.75 and every
later one at 0, so the logged spend reaches the cap on the first request after the dry run and the logged
total is exactly 2.75 (tests/remote/test_spend_control.py: the call that reaches the cap raises).

A fifth run, the W-BIG run, follows the normal run, names the normal run's re-check revision and adds the
W-BIG document with the fewest operations to the slice, at a configured price of USD 1 a token. The
normal run re-checked W-GURU and W-REST whole, so the cache leaves the dry run and the rest of the
W-GURU and W-REST re-check nothing to send: the dry run projects at the configured price, the
projection without W-BIG is under the cap, and the projection with W-BIG, priced at USD 1 for each of
its tokens, is over it. The W-BIG part is dropped and reported and the re-check goes on (card, Addendum
1 D; implementer ruling "within the cap is strictly under it"). The run's confirmation runs W-BIG per
specification and under the W-BIG union. Embedding the W-BIG document locally with bge-small took
952 s on the real document (ticket #37), and no assertion here reads what those vectors rank. So before the W-BIG run, the
shared cache gets a seeded unit vector under the local embedder's real key for every text the run
embeds locally. Those are the document-mode texts the confirmation cuts from that document, for each
build of the normal run's confirmation cells with a dense or hybrid cell, at the normal run's window,
with the document loaded from w-big/ and built by OpenApiAdapter rooted there. They also include the
query-mode text of each of that document's W-BIG queries. Only keys the cache lacks are put, so no
vector an earlier run embedded is replaced. The run then reads those texts' vectors
from the cache; its W-BIG measures mean nothing, and no test asserts them. The re-check's drop branch
reads only the W-BIG token count, which the stand-in vectors leave as it is.

Every run is made with no person present (input() raises, stdin is empty) and behind a network guard
that lets a connection reach only a loopback address and records any other attempt. Every run reads a
pinned retriever clock (Bundle, round 4, a). It steps 1 ms a reading, far under the card's 250 ms
limit, so a loaded machine cannot disqualify cells on latency and change what a run carries. The
latency run alone steps 300 ms, over the limit.
"""

import builtins
import dataclasses
import io
import ipaddress
import itertools
import json
import re
import socket
import threading
import time
from collections import defaultdict
from types import SimpleNamespace

import numpy as np
import pytest
import yaml
from hub_offline import take_hub_offline

from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key
from jsonrag.loader import load
from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.queries import load_queries
from jsonrag_eval.routing import RoutingError
from jsonrag_eval.runs import RunRefused
from p1_retrieval.decision import COMPARATOR, CONTROL
from p1_retrieval.indexes import Build, Piece
from p1_retrieval.run import run_card

# The runs chain, so one worker builds each run once (#78).
pytestmark = pytest.mark.xdist_group("p1-scratch-run")

METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
QUERIES_PER_DOCUMENT = 3
W_GURU_DOCUMENTS = 4
SCRATCH_CELLS = (
    CONTROL.id,
    COMPARATOR.id,
    "operation.full.none.hybrid.off",
    "operation.full.none.bm25-ident.on",
    "operation.full.long.dense.off",
    "operation.full.long.bm25-default.off",
    "recursive-json.none.bm25-default.off",
)

# The card's cap and the projection run's prices (module docstring).
CAP_USD = 2.50
FIRST_REPLY_COST = 2.40
CAP_REPLY_COST = 2.75
# The W-BIG run's configured price: USD 1 a token, so any W-BIG re-check text of three or more tokens
# projects over the cap.
W_BIG_PRICE_PER_TOKEN = 1.0
# The seed of the stand-in vectors the cache holds for the W-BIG document's texts (module docstring).
W_BIG_VECTOR_SEED = 37
# The card's latency limit, 250 ms on a retriever's worst p95 (Bundle, round 4, a). The two clock steps
# are named by where they sit against it: the latency run's step, over it.
LATENCY_LIMIT_SECONDS = 0.25
OVER_LIMIT_STEP_SECONDS = 0.3
# The clock step of every other run: 1 ms, 250 times under the limit, so no retriever's p95 crosses it
# however loaded the machine is, and every run's grid decision is the same (module docstring).
UNDER_LIMIT_STEP_SECONDS = 0.001
RECHECK_MODEL = "openai/text-embedding-3-large"
LIST_PRICE_PER_TOKEN = 1.3e-7

# The stub's embeddings path: its API root /api/v1, then /embeddings (tests/conftest.py).
EMBEDDINGS = ("POST", "/api/v1/embeddings")
PROVIDER_MESSAGE = "No endpoints available for this model"
PROVIDER_FAILURE = json.dumps({"error": {"message": PROVIDER_MESSAGE, "code": 503}})

STAGES = {"grid", "confirmation", "recheck"}

# Conditions of the confirmation (Behaviour 10; implementer ruling naming them own, w-guru-all,
# w-big-all, pool-1, pool-10, pool-30): W-REST and W-SOC at their own scope, and the pooled sets of
# W-GURU queries. The W-BIG conditions run none of this slice's queries, so they may appear or not.
CONFIRMATION_CONDITIONS = {
    ("w-rest", "own"),
    ("w-soc", "own"),
    ("w-guru", "w-guru-all"),
    ("w-guru", "pool-1"),
    ("w-guru", "pool-10"),
    ("w-guru", "pool-30"),
}
W_BIG_CONDITIONS = {("w-big", "own"), ("w-big", "w-big-all")}

LATENCY_FIELDS = {"latency_p50", "latency_p95"}

# The retrievers that use the re-check's remote embedding; a BM25 configuration sends nothing (run.pyi,
# CardRun.recheck and CardRun.run_cells).
REMOTE_RETRIEVERS = {"dense", "hybrid"}


class PersonAsked(BaseException):
    """The run asked a person for input; a BaseException so no fallback can swallow it."""


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def workload_directory(root, workload):
    """The corpus directory whose queries.jsonl holds the workload's queries, by the rows' own field."""
    [directory] = [
        path.parent for path in sorted(root.rglob("queries.jsonl")) if read_rows(path)[0]["workload"] == workload
    ]
    return directory


def count_operations(document):
    return sum(
        1
        for path, item in (document.get("paths") or {}).items()
        if isinstance(item, dict) and not str(path).startswith("x-")
        for method in item
        if method in METHODS
    )


def documents_of(directory):
    return sorted({row["doc"] for row in read_rows(directory / "queries.jsonl")})


def parse_document(directory, name):
    """A W-GURU or W-REST document parsed by PyYAML's C loader, only to count its operations: the
    product loader's round-trip parse of the 70 W-GURU documents took 42 s of the normal run's setup,
    this one 5 s, with the same count for every W-GURU and W-REST document (ticket #37 ledger)."""
    return yaml.load((directory / name).read_text(encoding="utf-8"), Loader=yaml.CSafeLoader)


def build_operation(tag, number):
    return {
        "operationId": f"{tag}{number}",
        "summary": f"{tag} operation {number}",
        "description": f"Reads the {tag} record number {number}.",
        "responses": {"200": {"description": "ok"}},
    }


def build_document(tag, operations):
    """An OpenAPI document of `operations` GET operations, /<tag>/item0 and on."""
    paths = {f"/{tag}/item{number}": {"get": build_operation(tag, number)} for number in range(operations)}
    return {"openapi": "3.0.3", "info": {"title": tag, "version": "1.0.0"}, "paths": paths}


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def write_workload(root, workload, documents, style, *, meta=False, equiv=False):
    """A workload of the documents given, each as (name, operations): the document's file and three queries on its first
    three operations, ids <workload>-0001 and on, with the metadata and equivalents files the loader reads for it."""
    directory = root / workload
    rows = []
    for name, operations in documents:
        tag = name.removesuffix(".json")
        (directory / name).parent.mkdir(parents=True, exist_ok=True)
        (directory / name).write_text(json.dumps(build_document(tag, operations)), encoding="utf-8")
        rows += [
            {
                "id": f"{workload}-{len(rows) + number + 1:04d}",
                "workload": workload,
                "doc": name,
                "style": style[number % len(style)],
                "query": f"read the {tag} record number {number}",
                "gold_ops": [["GET", f"/{tag}/item{number}"]],
                "gold_pointer": None,
            }
            for number in range(QUERIES_PER_DOCUMENT)
        ]
    write_jsonl(directory / "queries.jsonl", rows)
    if meta:
        write_jsonl(directory / "query_meta.jsonl", [{"id": row["id"], "kind": "op", "persona": None} for row in rows])
    if equiv:
        write_jsonl(directory / "gold_equiv.jsonl", [{"id": row["id"], "equiv": [[]]} for row in rows])
    return rows


@pytest.fixture(scope="module", autouse=True)
def hand_corpus(tmp_path_factory):
    """The hand-written corpus (module docstring), which p1_retrieval.run reads for the whole module."""
    root = tmp_path_factory.mktemp("hand-corpus")
    guru = [(f"guru-{letter}.json", operations) for letter, operations in zip("abcd", (14, 13, 12, 11), strict=True)]
    write_workload(root, "w-guru", guru, ("llm", "llm", "human"), meta=True, equiv=True)
    sample = {"docs": [{"doc": name, "quartile": 1 + index} for index, (name, _) in enumerate(guru)]}
    (root / "w-guru" / "sample.json").write_text(json.dumps({**sample, "expansion_2026_11_11": {"docs": []}}))
    write_workload(root, "w-rest", [("rest-a.json", 3)], ("benchmark",))
    write_workload(root, "w-big", [("big-a.json", 5)], ("llm",), meta=True, equiv=True)
    for service, operations in (("svc1", 3), ("svc2", 2)):
        path = root / "w-soc" / "domain-a" / service / "openapi.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(build_document(f"soc-{service}", operations)), encoding="utf-8")
    soc_rows = [
        {
            "id": f"w-soc-{number + 1:04d}",
            "workload": "w-soc",
            "doc": "domain-a",
            "style": "benchmark",
            "query": f"read the soc-svc1 record number {number}",
            "gold_ops": [["GET", f"/soc-svc1/item{number}"]],
            "gold_pointer": None,
        }
        for number in range(QUERIES_PER_DOCUMENT)
    ]
    write_jsonl(root / "w-soc" / "queries.jsonl", soc_rows)
    resolved = [
        {"id": row["id"], "gold": [{"op": row["gold_ops"][0], "service_files": ["domain-a/svc1/openapi.json"]}]}
        for row in soc_rows
    ]
    write_jsonl(root / "w-soc" / "gold_ops_resolved.jsonl", resolved)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("p1_retrieval.run.CORPUS", str(root))
        yield root


@pytest.fixture(scope="module")
def corpus_slice(hand_corpus):
    """The scratch slice's documents by workload, and the operations each counts (module docstring)."""
    guru = workload_directory(hand_corpus, "w-guru")
    guru_operations = {name: count_operations(parse_document(guru, name)) for name in documents_of(guru)}
    rest = workload_directory(hand_corpus, "w-rest")
    rest_operations = {name: count_operations(parse_document(rest, name)) for name in documents_of(rest)}
    soc = workload_directory(hand_corpus, "w-soc")
    soc_files = {name: sorted((soc / name).rglob("openapi.json")) for name in documents_of(soc)}
    soc_operations = {
        name: sum(count_operations(json.loads(path.read_text(encoding="utf-8"))) for path in files)
        for name, files in soc_files.items()
        if len(files) >= 2
    }
    chosen_guru = sorted((ops, name) for name, ops in guru_operations.items() if ops > 10)[:W_GURU_DOCUMENTS]
    chosen_rest = min((ops, name) for name, ops in rest_operations.items())
    chosen_soc = min((ops, name) for name, ops in soc_operations.items())
    return SimpleNamespace(
        documents={
            "w-guru": [name for _, name in chosen_guru],
            "w-rest": [chosen_rest[1]],
            "w-soc": [chosen_soc[1]],
            "w-big": [],
        },
        operations={
            "w-guru": {name: ops for ops, name in chosen_guru},
            "w-rest": {chosen_rest[1]: chosen_rest[0]},
            "w-soc": {chosen_soc[1]: chosen_soc[0]},
        },
    )


@pytest.fixture(scope="module")
def embedding_cache(tmp_path_factory):
    return tmp_path_factory.mktemp("embedding-cache")


def toml_value(value):
    return json.dumps(value) if isinstance(value, str | list) else repr(value)


def recheck_table(stub, revision, keys, **changes):
    """The [recheck] table: the stub as a local model, denying data collection, at the card's cap and
    list price, with the changes given (a value of None leaves the key out)."""
    table = {
        "provider": "local",
        "base_url": stub.base_url,
        "model": RECHECK_MODEL,
        "revision": revision,
        "input_limit": 8191,
        "data_collection": "deny",
        "cap_usd": CAP_USD,
        "price_per_token": LIST_PRICE_PER_TOKEN,
        "keys": str(keys),
        "key": "RECHECK_API_KEY",
        **changes,
    }
    return {key: value for key, value in table.items() if value is not None}


def write_configuration(directory, *, card_directory, cache, recheck, documents):
    """The run configuration file, as the card's own: top-level keys, [recheck], and a [scratch] slice."""
    lines = [
        f"directory = {toml_value(str(card_directory))}",
        f"cache = {toml_value(str(cache))}",
        "budget_minutes = 240",
        "rulings = []",
        "ledgers = []",
        "",
        "[recheck]",
        *(f"{key} = {toml_value(value)}" for key, value in recheck.items()),
        "",
        "[scratch]",
        f"queries = {QUERIES_PER_DOCUMENT}",
        f"cells = {toml_value(list(SCRATCH_CELLS))}",
        "",
        "[scratch.documents]",
        *(f"{toml_value(workload)} = {toml_value(names)}" for workload, names in documents.items()),
    ]
    path = directory / "card.toml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_keys(directory):
    path = directory / "keys.env"
    path.write_text("RECHECK_API_KEY=sk-stub-recheck\nOPENROUTER_API_KEY=sk-or-v1-stub\n", encoding="utf-8")
    return path


def guard(patch, off_machine):
    """No person and no network off this machine for the length of a run: input() raises, stdin is
    closed, and a connection to anything but a loopback address is recorded and refused."""
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex

    def is_on_machine(sock, address):
        if sock.family not in (socket.AF_INET, socket.AF_INET6):
            return True
        try:
            return ipaddress.ip_address(address[0]).is_loopback
        except ValueError:
            return False

    def guarded_connect(sock, address):
        if not is_on_machine(sock, address):
            off_machine.append(address)
            raise ConnectionRefusedError(f"the run tried to reach {address!r} off this machine")
        return connect(sock, address)

    def guarded_connect_ex(sock, address):
        if not is_on_machine(sock, address):
            off_machine.append(address)
            raise ConnectionRefusedError(f"the run tried to reach {address!r} off this machine")
        return connect_ex(sock, address)

    def ask_person(*args):
        raise PersonAsked("the run asked a person for input")

    patch.setattr(socket.socket, "connect", guarded_connect)
    patch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    patch.setattr(builtins, "input", ask_person)
    patch.setattr("sys.stdin", io.StringIO(""))
    take_hub_offline(patch)


def price_replies(stub, costs):
    """Every successful embeddings reply the stub sends carries the next of costs as usage.cost."""
    respond = stub.respond
    lock = threading.Lock()

    def respond_priced(method, path, raw):
        answer = respond(method, path, raw)
        if (method, path) != EMBEDDINGS or answer.status != 200:
            return answer
        with lock:
            cost = next(costs)
        payload = json.loads(answer.body)
        payload["usage"]["cost"] = cost
        return dataclasses.replace(answer, body=json.dumps(payload))

    stub.respond = respond_priced


def fail_first_batch(stub):
    """Every attempt at the first embeddings batch the stub receives, and only those, is answered 503."""
    respond = stub.respond
    lock = threading.Lock()
    first = {}

    def respond_failing(method, path, raw):
        answer = respond(method, path, raw)
        if (method, path) != EMBEDDINGS:
            return answer
        texts = json.loads(raw)["input"]
        with lock:
            failing = first.setdefault("input", texts)
        if texts != failing:
            return answer
        return dataclasses.replace(answer, status=503, body=PROVIDER_FAILURE)

    stub.respond = respond_failing


def scratch_run(
    tmp_path_factory,
    make_provider_stub,
    corpus_slice,
    embedding_cache,
    label,
    arrange_stub=None,
    revision=None,
    documents=None,
    price_per_token=LIST_PRICE_PER_TOKEN,
    arrange_run=None,
):
    """One scratch run of the card from its configuration file, its stub arranged first and arrange_run
    given the run's monkeypatch. The re-check revision is stub-<label> and the documents the slice's
    unless given."""
    workspace = tmp_path_factory.mktemp(f"{label}-run")
    card_directory = workspace / "card-directory"
    card_directory.mkdir()
    stub = make_provider_stub()
    if arrange_stub is not None:
        arrange_stub(stub)
    stub.start()
    path = write_configuration(
        workspace,
        card_directory=card_directory,
        cache=embedding_cache,
        recheck=recheck_table(
            stub, revision or f"stub-{label}", write_keys(workspace), price_per_token=price_per_token
        ),
        documents=documents or corpus_slice.documents,
    )
    report = []
    off_machine = []
    try:
        with pytest.MonkeyPatch.context() as patch:
            guard(patch, off_machine)
            # huggingface_hub fetches its agent registry from the Hub on a process's first call once the cached copy
            # is a day old, so each run meets an unfetched one: otherwise the guard is tested about once a day (#95).
            patch.setattr("huggingface_hub.constants.AGENT_HARNESSES_PATH", str(workspace / "agent-harnesses.json"))
            patch.setattr("huggingface_hub.utils._detect_agent._registry", None)
            patch.setattr("p1_retrieval.retrievers.time", SteppedClock(UNDER_LIMIT_STEP_SECONDS))
            if arrange_run is not None:
                arrange_run(patch)
            outcome = run_card(path, is_scratch=True, report=report.append)
    finally:
        stub.stop()
    return SimpleNamespace(
        outcome=outcome,
        report=report,
        received=list(stub.received),
        off_machine=off_machine,
        card_directory=card_directory,
    )


@pytest.fixture(scope="module")
def normal_run(tmp_path_factory, make_provider_stub, corpus_slice, embedding_cache):
    return scratch_run(tmp_path_factory, make_provider_stub, corpus_slice, embedding_cache, "normal")


@pytest.fixture(scope="module")
def projection_run(tmp_path_factory, make_provider_stub, corpus_slice, embedding_cache, normal_run):
    costs = itertools.chain([FIRST_REPLY_COST], itertools.repeat(0.0))
    return scratch_run(
        tmp_path_factory,
        make_provider_stub,
        corpus_slice,
        embedding_cache,
        "projection",
        lambda stub: price_replies(stub, costs),
    )


@pytest.fixture(scope="module")
def failing_run(tmp_path_factory, make_provider_stub, corpus_slice, embedding_cache, normal_run):
    return scratch_run(tmp_path_factory, make_provider_stub, corpus_slice, embedding_cache, "failing", fail_first_batch)


@pytest.fixture(scope="module")
def cap_run(tmp_path_factory, make_provider_stub, corpus_slice, embedding_cache, projection_run):
    costs = itertools.chain([CAP_REPLY_COST], itertools.repeat(0.0))
    return scratch_run(
        tmp_path_factory,
        make_provider_stub,
        corpus_slice,
        embedding_cache,
        "cap",
        lambda stub: price_replies(stub, costs),
        revision="stub-projection",
    )


@pytest.fixture(scope="module")
def w_big_document(hand_corpus):
    """The W-BIG document with the fewest operations."""
    big = workload_directory(hand_corpus, "w-big")
    return min((count_operations(load(big, name).document), name) for name in documents_of(big))[1]


@pytest.fixture(scope="module")
def w_big_cached(hand_corpus, build_loaded, bge_small, embedding_cache, normal_run, w_big_document):
    """The shared cache, also holding a seeded unit vector under bge-small's key for every text the
    W-BIG run embeds locally: the document-mode texts of each confirmation build with a dense or hybrid
    cell, cut from the W-BIG document, and the query-mode text of each of that document's W-BIG queries
    (Bundle, round 2, a to e). Only keys the cache lacks are put (module docstring)."""
    root = hand_corpus / "w-big"
    graph = build_loaded(root, w_big_document, OpenApiAdapter(root=root)).graph
    window = normal_run.outcome.measured["window"]
    embedding = {
        Build.of(summary.cell)
        for summary in summaries_at(normal_run, "confirmation")
        if summary.cell.retriever in REMOTE_RETRIEVERS
    }
    builds = sorted(embedding, key=lambda build: build.id)
    documents = dict.fromkeys(text for build in builds for entry in Piece(build, graph, window).texts for text in entry)
    queries = dict.fromkeys(
        query.text for query in load_queries("w-big", root=hand_corpus) if query.doc == w_big_document
    )
    cache = FileEmbeddingCache(embedding_cache)
    keys = [
        *(make_cache_key(bge_small, "document", text) for text in documents),
        *(make_cache_key(bge_small, "query", text) for text in queries),
    ]
    missing = [key for key, row in zip(keys, cache.get(keys), strict=True) if row is None]
    dimension = np.asarray(bge_small.embed(["W-BIG"], "document")).shape[1]
    rows = np.random.default_rng(W_BIG_VECTOR_SEED).standard_normal((len(missing), dimension))
    cache.put(missing, (rows / np.linalg.norm(rows, axis=1, keepdims=True)).astype(np.float32))
    return embedding_cache


@pytest.fixture(scope="module")
def w_big_run(tmp_path_factory, make_provider_stub, corpus_slice, w_big_cached, w_big_document):
    return scratch_run(
        tmp_path_factory,
        make_provider_stub,
        corpus_slice,
        w_big_cached,
        "w-big",
        revision="stub-normal",
        documents={**corpus_slice.documents, "w-big": [w_big_document]},
        price_per_token=W_BIG_PRICE_PER_TOKEN,
    )


class SteppedClock:
    """The clock the retrievers' timing wrapper reads (Bundle, round 4, a): perf_counter moves on by step at
    every reading, so every query's latency is at least step; the rest of the time module is the real one."""

    def __init__(self, step):
        self._step = step
        self._readings = itertools.count()
        self._lock = threading.Lock()

    def perf_counter(self):
        with self._lock:
            return next(self._readings) * self._step

    def __getattr__(self, name):
        return getattr(time, name)


def pin_retriever_clock(patch):
    patch.setattr("p1_retrieval.retrievers.time", SteppedClock(OVER_LIMIT_STEP_SECONDS))


@pytest.fixture(scope="module")
def latency_run(tmp_path_factory, make_provider_stub, corpus_slice, embedding_cache, normal_run):
    return scratch_run(
        tmp_path_factory,
        make_provider_stub,
        corpus_slice,
        embedding_cache,
        "latency",
        revision="stub-normal",
        arrange_run=pin_retriever_clock,
    )


# The runs whose re-check sends requests, and every run.
EVERY_RUN = [
    pytest.param("normal_run", id="normal"),
    pytest.param("projection_run", id="stopped-by-the-projection"),
    pytest.param("failing_run", id="partial-after-a-provider-failure"),
    pytest.param("cap_run", id="stopped-by-the-logged-spend"),
]
ALL_RUNS = [
    *EVERY_RUN,
    pytest.param("w_big_run", id="w-big-part-dropped"),
    pytest.param("latency_run", id="every-cell-over-the-latency-limit"),
]


def summaries_at(run, stage):
    return [summary for summary in run.outcome.summaries if summary.stage == stage]


def row_cell_id(row):
    """A per-query row's cell id, by the Cell contract's rule: P.E.H.R.F, a null E left out."""
    levels = (row.partition, row.embedded_text, row.breadcrumb, row.retriever, row.filter)
    return ".".join(level for level in levels if level is not None)


def stated_amounts(lines):
    return {float(number) for line in lines for number in re.findall(r"\d+(?:\.\d+)?", line)}


def embeddings_requests(run):
    return [request for request in run.received if (request.method, request.path) == EMBEDDINGS]


def recheck_results(run):
    return {(summary.cell.id, summary.workload, summary.condition) for summary in summaries_at(run, "recheck")}


def truncation_shares_by_build(run):
    """The truncated shares the grid summaries of the embedding retrievers (dense, hybrid) report, by
    (index build, workload, condition, decisive)."""
    shares = defaultdict(set)
    for summary in summaries_at(run, "grid"):
        if summary.cell.retriever in ("dense", "hybrid"):
            build = (summary.cell.partition, summary.cell.embedded_text, summary.cell.breadcrumb)
            shares[(build, summary.workload, summary.condition, summary.is_decisive)].add(summary.truncated_share)
    return dict(shares)


def comparable_summaries(run, stage):
    return sorted(
        json.dumps(summary.model_dump(mode="json", exclude=LATENCY_FIELDS), sort_keys=True)
        for summary in summaries_at(run, stage)
    )


# Criterion 2, Behaviour 9: one run, the rule applied between stages, no person choosing.


def test_scratch_run_of_the_card_completes_with_no_person_present(normal_run):
    assert normal_run.outcome.status == "complete"


def test_scratch_run_passes_through_the_grid_the_confirmation_and_the_recheck(normal_run):
    stages = {summary.stage for summary in normal_run.outcome.summaries}
    assert STAGES - stages == set()


def test_recheck_runs_only_cells_the_decision_rule_took_from_the_grid(normal_run):
    grid = {summary.cell.id for summary in summaries_at(normal_run, "grid")}
    recheck = {summary.cell.id for summary in summaries_at(normal_run, "recheck")}
    assert (recheck != set(), recheck - grid) == (True, set())


# Criterion 1, Behaviour 10: the grid under bge-small-en-v1.5; short-breadcrumb cells only from the
# conditional.


def test_grid_rows_are_embedded_under_bge_small(normal_run):
    models = {row.embedding_model.removeprefix("BAAI/") for row in normal_run.outcome.rows["grid"]}
    assert models == {"bge-small-en-v1.5"}


def test_every_grid_cell_of_the_slice_is_in_the_grid_summaries(normal_run):
    summarised = {summary.cell.id for summary in summaries_at(normal_run, "grid")}
    assert set(SCRATCH_CELLS) - summarised == set()


def test_grid_cells_beyond_the_slice_are_only_short_breadcrumb_cells(normal_run):
    extra = {summary.cell.breadcrumb for summary in summaries_at(normal_run, "grid")} - {"none", "long"}
    assert extra <= {"short"}


# Criterion 3, Behaviour 10: the confirmation's workloads and conditions.


@pytest.mark.parametrize("workload", ["w-rest", "w-soc"])
def test_confirmation_runs_the_control_cell_and_operation_full_dense_on_the_workload(workload, normal_run):
    cells = {
        summary.cell.id
        for summary in summaries_at(normal_run, "confirmation")
        if (summary.workload, summary.condition) == (workload, "own")
    }
    assert {CONTROL.id, COMPARATOR.id} - cells == set()


def test_confirmation_covers_w_rest_w_soc_and_the_pooled_w_guru_conditions(normal_run):
    covered = {(summary.workload, summary.condition) for summary in summaries_at(normal_run, "confirmation")}
    assert covered - W_BIG_CONDITIONS == CONFIRMATION_CONDITIONS


# Criterion 4, Behaviour 10: each query searches only its scope. A pool of one is the query's own
# document alone, so it answers each query exactly as the query's own scope does; and a row's doc_ops
# counts the operations of what the query's document names (implementer rulings on pool-1 and on W-SOC
# doc_ops).


@pytest.mark.parametrize("cell", [pytest.param(CONTROL.id, id="control"), pytest.param(COMPARATOR.id, id="comparator")])
def test_pool_of_one_answers_each_w_guru_query_as_its_own_scope_does(cell, normal_run):
    own = {
        row.query_id: row.hit_at_10
        for row in normal_run.outcome.rows["grid"]
        if (row_cell_id(row), row.workload, row.condition) == (cell, "w-guru", "own")
    }
    pool_of_one = {
        row.query_id: row.hit_at_10
        for row in normal_run.outcome.rows["confirmation"]
        if (row_cell_id(row), row.workload, row.condition) == (cell, "w-guru", "pool-1")
    }
    assert (pool_of_one != {}, {query: own.get(query) for query in pool_of_one}) == (True, pool_of_one)


@pytest.mark.parametrize(
    ("workload", "stage"),
    [pytest.param("w-guru", "grid", id="w-guru"), pytest.param("w-rest", "confirmation", id="w-rest")],
)
def test_single_document_row_counts_the_operations_of_its_own_document(workload, stage, normal_run, corpus_slice):
    counted = {(row.document, row.doc_ops) for row in normal_run.outcome.rows[stage] if row.workload == workload}
    assert counted == set(corpus_slice.operations[workload].items())


def test_w_soc_row_counts_the_operations_of_every_service_file_of_its_domain(normal_run, corpus_slice):
    counted = {row.doc_ops for row in normal_run.outcome.rows["confirmation"] if row.workload == "w-soc"}
    assert counted == set(corpus_slice.operations["w-soc"].values())


# Criterion 5, Behaviour 10: everything but the stubbed re-check stays on this machine.


@pytest.mark.parametrize("run", ALL_RUNS)
def test_scratch_run_opens_no_connection_off_this_machine(run, request):
    assert request.getfixturevalue(run).off_machine == []


# Criterion 8, Behaviour 9 and 14: a scratch run writes nothing in the card's directory, whatever its end.


@pytest.mark.parametrize("run", ALL_RUNS)
def test_scratch_run_writes_no_table_manifest_analysis_or_verdict(run, request):
    assert sorted(request.getfixturevalue(run).card_directory.rglob("*")) == []


# Criterion 9, Behaviour 13: the correctness checks run on every cell.


def test_every_grid_summary_carries_the_cells_correctness_checks(normal_run):
    grid = summaries_at(normal_run, "grid")
    assert (grid != [], [summary.cell.id for summary in grid if not summary.checks]) == (True, [])


# Criterion 9, Failure 17: a cell is never dropped from the tables, whatever its checks; the disqualified
# listing is the decision rule's and VERDICT.md's (tests/p1_retrieval/test_decision_disqualification.py,
# test_verdict_writing.py).


def test_every_grid_cell_of_the_slice_has_its_per_query_rows_in_the_tables(normal_run):
    tabled = {row_cell_id(row) for row in normal_run.outcome.rows["grid"]}
    assert set(SCRATCH_CELLS) - tabled == set()


# Criterion 9, Failure 17, through the runner: the latency run's pinned clock puts every query at 300 ms or
# more, over the card's 250 ms limit, so every retriever and with it every grid cell is disqualified; the
# cells stay in the tables, the runner's decision report lists each, carries none, and the run goes on
# (Bundle, round 4, b and c).


def disqualified_by_latency(run):
    """The slice's grid cells the report lists as disqualified for their retriever's p95 latency over 250 ms,
    in the line Bundle round 4 (c) gives."""
    return {
        cell
        for cell in SCRATCH_CELLS
        for line in run.report
        if re.match(
            rf"  disqualified {re.escape(cell)}: .*retriever {re.escape(cell.split('.')[-2])} p95 latency "
            r"\d+(?:\.\d+)? ms \(in [^)]+\) above 250 ms",
            line,
        )
    }


def test_grid_summaries_of_the_latency_run_hold_a_p95_over_the_limit(latency_run):
    p95s = [summary.latency_p95 for summary in summaries_at(latency_run, "grid")]
    assert (p95s != [], [p95 for p95 in p95s if p95 <= LATENCY_LIMIT_SECONDS]) == (True, [])


def test_cell_over_the_latency_limit_is_listed_as_disqualified_by_the_runner(latency_run):
    assert disqualified_by_latency(latency_run) == set(SCRATCH_CELLS)


def test_cell_over_the_latency_limit_keeps_its_per_query_rows_in_the_tables(latency_run):
    tabled = {row_cell_id(row) for row in latency_run.outcome.rows["grid"]}
    assert set(SCRATCH_CELLS) - tabled == set()


def test_cell_over_the_latency_limit_keeps_its_summary(latency_run):
    summarised = {summary.cell.id for summary in summaries_at(latency_run, "grid")}
    assert set(SCRATCH_CELLS) - summarised == set()


def test_grid_with_every_cell_disqualified_carries_no_configuration(latency_run):
    assert "grid decision: carried none" in "\n".join(latency_run.report)


def test_run_with_every_grid_cell_disqualified_goes_on_to_complete(latency_run):
    assert latency_run.outcome.status == "complete"


def test_confirmation_after_carrying_none_runs_only_the_control_cell_and_operation_full_dense(latency_run):
    confirmed = {summary.cell.id for summary in summaries_at(latency_run, "confirmation")}
    assert confirmed == {CONTROL.id, COMPARATOR.id}


# Criterion 10, Behaviour 11: the re-check through the factory's HTTP embedder with data_collection
# deny, its first configuration a dry run.


@pytest.mark.parametrize("run", EVERY_RUN)
def test_every_recheck_request_carries_data_collection_deny(run, request):
    sent = embeddings_requests(request.getfixturevalue(run))
    assert {received.body["provider"]["data_collection"] for received in sent} == {"deny"}


def test_dry_run_on_the_first_configuration_runs_alone_before_the_projection_stops_the_recheck(projection_run):
    assert len({summary.cell.id for summary in summaries_at(projection_run, "recheck")}) == 1


def test_dry_run_covers_w_guru_and_w_rest(projection_run):
    assert {summary.workload for summary in summaries_at(projection_run, "recheck")} == {"w-guru", "w-rest"}


def test_dry_run_configuration_is_one_that_embeds(projection_run):
    retrievers = {summary.cell.retriever for summary in summaries_at(projection_run, "recheck")}
    assert retrievers in ({"dense"}, {"hybrid"})


# Criterion 11, Failure 18: a projection over the cap without W-BIG stops the run.


def test_dry_run_projecting_over_the_cap_stops_the_run(projection_run):
    assert projection_run.outcome.status == "stopped"


def test_stopped_run_reports_the_cap_and_the_logged_total(projection_run):
    assert {CAP_USD, FIRST_REPLY_COST} - stated_amounts(projection_run.report) == set()


def test_projection_that_stops_the_run_is_over_the_cap_without_w_big(projection_run):
    assert projection_run.outcome.measured["recheck_projected_usd_no_w_big"] > CAP_USD


# Criterion 11, Failure 18: logged spend reaching the cap stops the run while the projection is under it.


def test_dry_run_with_nothing_to_send_projects_under_the_cap_so_the_recheck_goes_on(cap_run):
    assert cap_run.outcome.measured["recheck_projected_usd_no_w_big"] < CAP_USD


def test_logged_spend_reaching_the_cap_stops_the_run(cap_run):
    assert cap_run.outcome.status == "stopped"


def test_run_stopped_by_the_logged_spend_reports_the_cap_and_the_logged_total(cap_run):
    assert {CAP_USD, CAP_REPLY_COST} - stated_amounts(cap_run.report) == set()


def test_run_stopped_by_the_logged_spend_keeps_the_recheck_cells_it_finished(cap_run, projection_run):
    assert recheck_results(projection_run) - recheck_results(cap_run) == set()


def test_run_stopped_by_the_logged_spend_records_fewer_recheck_cells_than_a_complete_run(cap_run, normal_run):
    assert recheck_results(cap_run) < recheck_results(normal_run)


# Criterion 11, Addendum 1 D: a projection over the cap with W-BIG and under it without drops the W-BIG
# part, reports it, and the re-check goes on.


def test_w_big_run_projects_over_the_cap_with_w_big_and_under_it_without(w_big_run):
    measured = w_big_run.outcome.measured
    projections = (measured["recheck_projected_usd"], measured["recheck_projected_usd_no_w_big"])
    assert (projections[0] > CAP_USD, projections[1] < CAP_USD) == (True, True)


def test_w_big_part_projected_over_the_cap_is_dropped_from_the_recheck(w_big_run):
    assert "w-big" not in {summary.workload for summary in summaries_at(w_big_run, "recheck")}


def test_dropped_w_big_part_sends_nothing_to_the_recheck_endpoint(w_big_run):
    assert embeddings_requests(w_big_run) == []


def test_dropped_w_big_part_is_reported(w_big_run):
    lines = [line.lower() for line in w_big_run.report]
    assert [line for line in lines if "w-big" in line and ("drop" in line or "skip" in line)] != []


def test_recheck_goes_on_to_complete_after_the_w_big_part_is_dropped(w_big_run):
    assert w_big_run.outcome.status == "complete"


def test_recheck_after_the_dropped_w_big_part_runs_every_configuration_on_w_guru_and_w_rest(w_big_run, normal_run):
    assert recheck_results(w_big_run) == recheck_results(normal_run)


# Criterion 3, Behaviour 10: with a W-BIG document in the slice, the confirmation runs W-BIG per
# specification and under the W-BIG union.


def test_confirmation_runs_w_big_per_specification_and_under_the_w_big_union(w_big_run):
    covered = {(summary.workload, summary.condition) for summary in summaries_at(w_big_run, "confirmation")}
    assert W_BIG_CONDITIONS - covered == set()


# Criterion 12, Failure 19: a cell failing past the retries.


def test_cell_failing_past_the_retries_ends_the_run_partial(failing_run):
    assert failing_run.outcome.status == "partial"


def test_failed_cell_fails_with_the_providers_error(failing_run):
    assert {PROVIDER_MESSAGE in failed.error for failed in failing_run.outcome.failed} == {True}


def test_failed_cell_is_not_recorded_while_the_stages_other_cells_finish(failing_run, normal_run):
    finished = recheck_results(failing_run)
    assert (finished < recheck_results(normal_run), finished != set()) == (True, True)


def test_provider_failure_leaves_unrecorded_only_recheck_cells_that_embed_remotely(failing_run, normal_run):
    cells = {summary.cell.id: summary.cell for summary in summaries_at(normal_run, "recheck")}
    unrecorded = recheck_results(normal_run) - recheck_results(failing_run)
    retrievers = {cells[cell_id].retriever for cell_id, _, _ in unrecorded}
    assert (unrecorded != set(), retrievers - REMOTE_RETRIEVERS) == (True, set())


# Criterion 13, Failure 21: an endpoint the routing guard forbids for W-REST content stops the run before
# anything is sent. The stub is a loopback listener, where OpenRouter is refused even with deny (R10 e).


def test_recheck_endpoint_without_data_collection_deny_stops_the_run_before_the_stub_receives_anything(
    tmp_path, provider_stub, corpus_slice, embedding_cache, normal_run
):
    card_directory = tmp_path / "card-directory"
    card_directory.mkdir()
    recheck = recheck_table(
        provider_stub,
        "stub-normal",
        write_keys(tmp_path),
        provider="openrouter",
        data_collection=None,
        key="OPENROUTER_API_KEY",
    )
    path = write_configuration(
        tmp_path,
        card_directory=card_directory,
        cache=embedding_cache,
        recheck=recheck,
        documents=corpus_slice.documents,
    )
    with pytest.MonkeyPatch.context() as patch:
        guard(patch, [])
        with pytest.raises(RoutingError):
            run_card(path, is_scratch=True, report=[].append)
    assert provider_stub.received == []


# Criterion 6, Behaviour 9, Failure 20: a recorded run is never a scratch run by fallback. The only
# recorded-path call a test makes holds a [scratch] table, which the entry point refuses first, before the
# gate, the R check or anything is built (Bundle, round 2, N1; implementer ruling on the [scratch] table).


def test_recorded_run_of_a_configuration_holding_a_scratch_slice_refuses_without_running_as_scratch(
    tmp_path, provider_stub
):
    card_directory = tmp_path / "card-directory"
    card_directory.mkdir()
    path = write_configuration(
        tmp_path,
        card_directory=card_directory,
        cache=tmp_path / "embedding-cache",
        recheck=recheck_table(provider_stub, "stub-recorded", write_keys(tmp_path)),
        documents={"w-guru": [], "w-rest": [], "w-soc": [], "w-big": []},
    )
    report = []
    with pytest.MonkeyPatch.context() as patch:
        guard(patch, [])
        with pytest.raises(RunRefused) as refusal:
            run_card(path, is_scratch=False, report=report.append)
    written = sorted(card_directory.rglob("*"))
    named = "scratch" in str(refusal.value).lower()
    assert (named, report, provider_stub.received, written) == (True, [], [], [])


# Criterion 14, Behaviour 12: truncation is reported per (partition, embedded text, breadcrumb).


def test_truncation_is_one_share_per_index_build_whatever_the_retriever(normal_run):
    shares = truncation_shares_by_build(normal_run)
    assert (shares != {}, {key: len(values) for key, values in shares.items()}) == (True, dict.fromkeys(shares, 1))


# Criterion 16: two runs over the same cached vectors measure retrieval alike, latency excluded. The
# projection run reads every bge-small vector from the cache the normal run filled and finishes the grid
# and the confirmation before its re-check stops.


@pytest.mark.parametrize("stage", ["grid", "confirmation"])
def test_two_runs_over_the_same_cached_vectors_answer_every_query_alike(stage, normal_run, projection_run):
    first = sorted(row.model_dump_json() for row in normal_run.outcome.rows[stage])
    second = sorted(row.model_dump_json() for row in projection_run.outcome.rows[stage])
    assert (first != [], second) == (True, first)


@pytest.mark.parametrize("stage", ["grid", "confirmation"])
def test_two_runs_over_the_same_cached_vectors_summarise_alike_but_for_latency(stage, normal_run, projection_run):
    assert comparable_summaries(projection_run, stage) == comparable_summaries(normal_run, stage)
