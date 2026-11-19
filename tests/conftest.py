"""Shared by every test directory: the data contracts the two packages list, how a test reads the
version the code declares for one (.spec/p1-harness-core.md, requirement 10: each subclass declares
its version as the schema_version default), the one deterministic embedder for open text, and the
local bge-small-en-v1.5 embedder, and the built corpus.

A test that takes `data_contract` runs once per data contract the two packages list, so a contract
added to either package's CONTRACTS joins every such test without an edit here. The deterministic
embedder is an implementation of jsonrag.protocols.Embedder, the external boundary a dense retriever
reads, that embeds any text without a model. The local embedder runs bge-small-en-v1.5 on the CPU
provider and is built once per session, because building its ONNX session is the expensive part and no
test changes an embedder; the embedding and chunking tests both read it.

The built corpus is read-only data, read for real. It lives only in the main checkout, at
eval/corpus/data under the parent of git's common directory, whether the tests run there or in a
worktree. A test that takes `corpus_root` fails without it, saying where it looked. The directory is
also the default of the `corpus_directory` ini value, so a directory's conftest can decide at
collection time what to collect from it without finding the corpus by a rule of its own.

The JSON Pointer oracles are shared by every directory that checks pointers against an original
document: an RFC 6901 resolver, the leaf walk (a leaf is a scalar, an empty object or an empty array),
and the two hit checks, which pointers name nothing and which operations no pointer covers. An
operation is the subtree /paths/<path>/<method> (.spec/p1-harness-core.md, requirement 20); the hits
cover it when one of their pointers is the operation, lies inside it, or contains it, because a
minimal set names a wholly covered subtree by its root. They are written from RFC 6901 and requirement
20 rather than taken from a helper of the product or evaluation package, so a slip the code under test
shares with such a helper cannot pass. Tests and directory conftests get them through fixtures, as
they get read_version. Loading a document the way it enters the adapter (the loader, named by its path
relative to a root, then the adapter) is shared the same way, as build_loaded.

Temporary git repositories, run directories and run endings are shared by the run tests and the P1
verdict tests, which both finish a recorded run.

The run gate reads git in the repository it is given, and a recorded run reads the corpus checksum
list there, so each test builds its own repository through git itself: an integration branch named
`development` (.spec/p1-harness-core.md, requirement 24), a .gitignore that ignores the corpus data
directory the way the pinned corpus is ignored, and the corpus checksum list at
eval/corpus/SHA256SUMS. Git runs with no global or system configuration, a fixed identity, a pinned
commit date and a ceiling at the test's temporary directory, all set in the environment so the code
under test runs git the same way, and neither the user's git settings, the clock, nor a repository
above the test reaches a result.

A ToyRepository method arranges one working tree, one HEAD position or one broken repository; the
tests choose among them in their parametrize tables.

The provider stub is shared by the remote-client tests and the card runner tests, which point the
embedding re-check at it (.spec/p1-harness-core.md, requirements 16, 22, 23 and 26). It is the external
boundary the surface declares: an OpenAI-compatible provider on 127.0.0.1 at a free port, laid out
like OpenRouter's API, whose root is /api/v1 with /embeddings, /chat/completions and /credits beneath
it. No test reaches a hosted endpoint and none reads a real keys file. A test scripts the answers it
needs, in order, per endpoint, each in the full shape the provider sends; every request the stub
receives is recorded, so a test can assert that nothing was sent or how many attempts reached the
provider. An unscripted embeddings request is answered with one deterministic unit-length vector per
input text, so the embedder conformance suite can run against the stub; any other unscripted request
is answered 404 and fails the test that made it. `provider_stub` serves for one test; a fixture of
another scope builds its own through `make_provider_stub`.

The wire-fault endpoint is shared by the remote-client tests that need a fault the provider stub cannot
make: a connection dropped or reset, or a reply cut short. It lives in tests/wire_faults.py, beside this
file, whose actions a test file imports for its parametrize tables; `faulty_endpoint` builds started
endpoints from those actions, one per attempt, and stops them when the test ends.

The network guard `no_hosted_endpoint` is shared too. It refuses every IPv4 and IPv6 connection the
test process opens. A directory switches it on for all of its tests (tests/retrieval), or a test
takes it by name (the GPU cache filler's upload tests).
"""

import hashlib
import json
import math
import re
import shutil
import socket
import subprocess
import threading
from collections import deque
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from wire_faults import FaultyEndpoint

from jsonrag import contracts as product_contracts
from jsonrag.loader import load
from jsonrag.local_embedder import LocalEmbedder
from jsonrag.openapi import OpenApiAdapter
from jsonrag.protocols import Embedder
from jsonrag_eval import contracts as evaluation_contracts

DATA_CONTRACTS = (*product_contracts.CONTRACTS, *evaluation_contracts.CONTRACTS)

# Version changes a reader refuses while the code is at 0.x (requirement 11: another major, or any
# part while at 0.x), as (dotted part, step) for move_version_part.
VERSION_CHANGES = {
    "major-newer": (0, 1),
    "minor-newer": (1, 1),
    "patch-newer": (2, 1),
    "minor-older": (1, -1),
}


def find_corpus_directory():
    """eval/corpus/data under the main checkout, the parent of git's common directory; None when git
    cannot say where that is."""
    try:
        common_dir = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(common_dir).parent / "eval" / "corpus" / "data"


CORPUS = find_corpus_directory()


def pytest_addoption(parser):
    parser.addini(
        "corpus_directory",
        "Where the built corpus lives: eval/corpus/data under the main checkout.",
        default=str(CORPUS) if CORPUS is not None else "",
    )


def pytest_generate_tests(metafunc):
    if "data_contract" in metafunc.fixturenames:
        metafunc.parametrize(
            "data_contract",
            DATA_CONTRACTS,
            ids=[contract.__name__ for contract in DATA_CONTRACTS],
        )


@pytest.fixture(scope="session")
def corpus_root():
    """The built corpus directory of the main checkout. A test that reads it fails without it, saying
    where it looked."""
    if CORPUS is None or not CORPUS.is_dir():
        pytest.fail(f"no built corpus at {CORPUS}; these tests read it and fail without it")
    return CORPUS


def read_version(contract):
    """The version the code declares for a data contract: the default of its schema_version field."""
    return contract.model_fields["schema_version"].default


def move_version_part(version, part, step):
    """The version with one dotted part moved by step: the input of a refusal case."""
    parts = version.split(".")
    parts[part] = str(int(parts[part]) + step)
    return ".".join(parts)


def read_refusal_messages(refusal):
    """The error messages of a contract's refusal, without the echoed input."""
    return " | ".join(error["msg"] for error in refusal.value.errors())


@pytest.fixture(name="read_refusal_messages", scope="session")
def read_refusal_messages_fixture():
    """read_refusal_messages, for tests: what a refusal says, without the input it echoes."""
    return read_refusal_messages


@pytest.fixture(name="read_version", scope="session")
def read_version_fixture():
    """read_version, for tests and for the fixtures that build payloads or tables."""
    return read_version


@pytest.fixture(name="move_version_part", scope="session")
def move_version_part_fixture():
    """move_version_part, for tests: a version with one dotted part moved."""
    return move_version_part


@pytest.fixture(params=list(VERSION_CHANGES.values()), ids=list(VERSION_CHANGES))
def version_change(request):
    """One of VERSION_CHANGES, as (part, step): a test taking it runs once per change."""
    return request.param


@pytest.fixture
def data_contracts():
    """Every data contract the two packages list."""
    return DATA_CONTRACTS


class HostedEndpointCalled(BaseException):
    """A test tried to open a network connection off this machine. A BaseException, so no
    library's `except Exception` fallback can swallow it."""


@pytest.fixture
def no_hosted_endpoint(monkeypatch):
    """Refuses every IPv4 and IPv6 connection for the length of one test, and returns the exception a
    refused connection raises."""
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex
    network_families = (socket.AF_INET, socket.AF_INET6)

    def refuse_connect(sock, address):
        if sock.family in network_families:
            raise HostedEndpointCalled(f"a test tried to reach the hosted endpoint {address!r}")
        return connect(sock, address)

    def refuse_connect_ex(sock, address):
        if sock.family in network_families:
            raise HostedEndpointCalled(f"a test tried to reach the hosted endpoint {address!r}")
        return connect_ex(sock, address)

    monkeypatch.setattr(socket.socket, "connect", refuse_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse_connect_ex)
    return HostedEndpointCalled


_PREFIXES = {"document": "passage: ", "query": "query: "}


class _HashEmbedder(Embedder):
    """Correct and sync-only: one deterministic unit-length float32 row per text, the mode's input
    prefix included. aembed is the contract's default."""

    @property
    def model(self) -> str:
        return "toy/hash-embedder"

    @property
    def revision(self) -> str:
        return "1111111111111111111111111111111111111111"

    @property
    def input_limit(self) -> int:
        return 512

    def count_tokens(self, texts, mode):
        return [len(f"{_PREFIXES[mode]}{text}".split()) + 2 for text in texts]

    def embed(self, texts, mode):
        rows = np.zeros((len(texts), 8), dtype=np.float32)
        for row, text in zip(rows, texts, strict=True):
            digest = hashlib.sha256(f"{_PREFIXES[mode]}{text}".encode()).digest()
            row[:] = np.frombuffer(digest[:8], dtype=np.uint8).astype(np.float32) + 1.0
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)


@pytest.fixture
def hash_embedder():
    """An embedder for any text."""
    return _HashEmbedder()


@pytest.fixture(scope="session")
def bge_small():
    """bge-small-en-v1.5 at the embedder's default pinned revision, on the CPU provider."""
    return LocalEmbedder(provider="cpu")


ARRAY_INDEX = re.compile(r"0|[1-9][0-9]*")
MISSING = object()


def escape(token):
    """The RFC 6901 reference token for a key: ~ to ~0 first, / to ~1 second."""
    return str(token).replace("~", "~0").replace("/", "~1")


def resolve(document, pointer):
    """The value an RFC 6901 JSON Pointer names in the document, or MISSING when it names none. Each
    reference token is unescaped ~1 to / first and ~0 to ~ second; an array index is 0 or a number without
    a leading zero, below the array's length."""
    if pointer == "":
        return document
    if not pointer.startswith("/"):
        return MISSING
    value = document
    for token in pointer[1:].split("/"):
        key = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, dict) and key in value:
            value = value[key]
        elif isinstance(value, list) and ARRAY_INDEX.fullmatch(key) and int(key) < len(value):
            value = value[int(key)]
        else:
            return MISSING
    return value


def contains(ancestor, pointer):
    """Whether pointer is ancestor or lies inside it, comparing whole reference tokens."""
    return ancestor == "" or pointer == ancestor or pointer.startswith(f"{ancestor}/")


def document_leaves(node, pointer=""):
    """The pointer of every leaf under node, in document order: every scalar, empty object and empty
    array."""
    if isinstance(node, dict) and node:
        return [leaf for key, value in node.items() for leaf in document_leaves(value, f"{pointer}/{escape(key)}")]
    if isinstance(node, list) and node:
        return [leaf for index, value in enumerate(node) for leaf in document_leaves(value, f"{pointer}/{index}")]
    return [pointer]


def unresolved_pointers(hits, document):
    """Every pointer of the hits that names nothing in the document, in hit order."""
    return [pointer for hit in hits for pointer in hit.pointers if resolve(document, pointer) is MISSING]


def uncovered_operations(hits, operations):
    """The operations, given as pointers, that no pointer of any hit is, lies inside or contains."""
    covered = {pointer for hit in hits for pointer in hit.pointers}
    return [
        operation
        for operation in operations
        if not any(contains(operation, pointer) or contains(pointer, operation) for pointer in covered)
    ]


def build_loaded(root, document, adapter=None):
    """root/document loaded and built: the parsed document, the loader's Source and the unit graph."""
    source = load(root, document)
    graph = (adapter or OpenApiAdapter()).build(source.document, source.uri, source.sha256)
    return SimpleNamespace(document=source.document, source=source, graph=graph)


@pytest.fixture(scope="session")
def json_pointers():
    """The pointer oracles a directory's own checks build on: escape, resolve (MISSING when a pointer
    names nothing), contains and document_leaves."""
    return SimpleNamespace(
        escape=escape,
        resolve=resolve,
        missing=MISSING,
        contains=contains,
        document_leaves=document_leaves,
    )


@pytest.fixture(name="unresolved_pointers", scope="session")
def unresolved_pointers_fixture():
    """unresolved_pointers, for tests: the hit pointers that do not resolve in the document."""
    return unresolved_pointers


@pytest.fixture(name="uncovered_operations", scope="session")
def uncovered_operations_fixture():
    """uncovered_operations, for tests: the operations the union of the hits' pointers misses."""
    return uncovered_operations


@pytest.fixture(name="build_loaded", scope="session")
def build_loaded_fixture():
    """build_loaded, for tests: load root/document and build its unit graph."""
    return build_loaded


PINNED_COMMIT_DATE = "1794225600 +0000"
CHECKSUM_LIST_PATH = "eval/corpus/SHA256SUMS"
CORPUS_CHECKSUM_LIST = (
    "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08  data/openapi/petstore.json\n"
    "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae  data/postman/acme.postman_collection.json\n"
)
GIT_LOCATION_VARIABLES = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
)
RUN_END_DEFAULTS = {
    "config": '[run]\npartition = "operation"\n',
    "model_revisions": {"BAAI/bge-small-en-v1.5": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"},
    "cost_usd": 0.4375,
    "credit_before": 12.5,
    "credit_after": 12.0625,
    "diagnostics": (),
    "tables": {"operation-bge-small": "query,recall_at_10\nq-001,0.82\n"},
    "failed_cells": (),
    "stopped": False,
}


class ToyRepository:
    """A git repository built for one test, with `development` as its integration branch."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def git(self, *args: str) -> str:
        """Run git in the repository and return what it printed."""
        completed = subprocess.run(
            ["git", *args],
            cwd=self.path,
            capture_output=True,
            text=True,
            check=True,
        )
        return completed.stdout.strip()

    def head(self) -> str:
        """The commit HEAD points at."""
        return self.git("rev-parse", "HEAD")

    def write(self, relative: str, text: str) -> None:
        """Write a file in the working tree, byte for byte as UTF-8, without staging it."""
        target = self.path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))

    def commit_all(self, message: str) -> str:
        """Stage every change in the working tree, commit it, and return the new commit."""
        self.git("add", "--all")
        self.git("commit", "--quiet", "--message", message)
        return self.head()

    # Working trees. Each leaves HEAD at the tip of development.

    def leave_as_committed(self) -> None:
        """The tree exactly as the last commit left it."""

    def modify_tracked_file(self) -> None:
        self.write("README.md", "Edited after the last commit.\n")

    def stage_change(self) -> None:
        self.write("README.md", "Edited and staged, never committed.\n")
        self.git("add", "README.md")

    def add_untracked_file(self) -> None:
        self.write("notes.txt", "Scratch notes, never added.\n")

    def delete_tracked_file(self) -> None:
        (self.path / "README.md").unlink()

    def add_ignored_corpus_file(self) -> None:
        self.write("eval/corpus/data/openapi/petstore.json", '{"openapi": "3.0.3"}\n')

    # HEAD positions. Each leaves the tree clean.

    def commit_off_development(self) -> None:
        """HEAD on a branch whose last commit development has not merged."""
        self.git("checkout", "--quiet", "-b", "feat/toy-experiment")
        self.write("experiment.toml", 'partition = "operation"\n')
        self.commit_all("Try an experiment development has not merged")

    def commit_orphan_history(self) -> None:
        """HEAD on a history that shares no commit with development."""
        self.git("checkout", "--quiet", "--orphan", "unrelated")
        self.write("unrelated.txt", "A history that shares no commit with development.\n")
        self.commit_all("Start a history unrelated to development")

    def drop_development(self) -> None:
        """No development ref at all: the branch is renamed to main."""
        self.git("branch", "--move", "development", "main")

    def detach_at_older_commit(self) -> None:
        """HEAD detached at a commit development has since moved past."""
        self.write("CHANGELOG.md", "A second commit on development.\n")
        self.commit_all("Move development on")
        self.git("checkout", "--quiet", "--detach", "HEAD~1")

    def check_out_merged_branch(self) -> None:
        """HEAD on a branch development merged and then moved past."""
        self.git("checkout", "--quiet", "-b", "feat/merged-experiment")
        self.write("experiment.toml", 'partition = "operation"\n')
        self.commit_all("Add an experiment development will merge")
        self.git("checkout", "--quiet", "development")
        self.git("merge", "--quiet", "--ff-only", "feat/merged-experiment")
        self.write("CHANGELOG.md", "Development moved past the merge.\n")
        self.commit_all("Move development past the merge")
        self.git("checkout", "--quiet", "feat/merged-experiment")

    # Broken repositories, where git itself fails.

    def corrupt_index(self) -> None:
        """git status fails: the index is not an index."""
        (self.path / ".git" / "index").write_bytes(b"not a git index\n")

    def unborn_head(self) -> None:
        """Git cannot resolve HEAD: it names a branch with no commit."""
        self.git("symbolic-ref", "HEAD", "refs/heads/unborn")

    def remove_git_directory(self) -> None:
        """Every git command fails: the directory is no longer a repository."""
        shutil.rmtree(self.path / ".git")


@pytest.fixture
def toy_repo(tmp_path, monkeypatch):
    """A clean repository whose HEAD is the tip of `development`, holding one commit with a README,
    a .gitignore that ignores eval/corpus/data/, and the corpus checksum list."""
    global_config = tmp_path / "gitconfig"
    global_config.write_text("", encoding="utf-8")
    for name in GIT_LOCATION_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Toy Runner")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "toy-runner@example.invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Toy Runner")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "toy-runner@example.invalid")
    monkeypatch.setenv("GIT_AUTHOR_DATE", PINNED_COMMIT_DATE)
    monkeypatch.setenv("GIT_COMMITTER_DATE", PINNED_COMMIT_DATE)
    path = tmp_path / "repo"
    path.mkdir()
    repo = ToyRepository(path)
    repo.git("init", "--quiet")
    repo.git("symbolic-ref", "HEAD", "refs/heads/development")
    repo.write("README.md", "A toy repository for the run tests.\n")
    repo.write(".gitignore", "eval/corpus/data/\n")
    repo.write(CHECKSUM_LIST_PATH, CORPUS_CHECKSUM_LIST)
    repo.commit_all("Start the toy repository")
    return repo


@pytest.fixture
def run_directory(tmp_path):
    """An empty directory for a run to write its tables and manifest into."""
    directory = tmp_path / "run"
    directory.mkdir()
    return directory


@pytest.fixture
def run_end_fields():
    """Build the fields of a RunEnd: a run that finished its one cell, changed by the fields given.
    A test passes every field it asserts on, so its expectation is in its own file."""

    def build(**changes):
        return {**RUN_END_DEFAULTS, **changes}

    return build


API_ROOT = "/api/v1"
ENDPOINTS = {
    ("POST", f"{API_ROOT}/embeddings"): "embeddings",
    ("POST", f"{API_ROOT}/chat/completions"): "chat/completions",
    ("GET", f"{API_ROOT}/credits"): "credits",
}
EMBEDDING_MODEL = "openai/text-embedding-3-small"
CHAT_MODEL = "meta-llama/llama-3.3-70b-instruct"


@dataclass(frozen=True)
class Received:
    """One request as it reached the stub: its method, its path and its JSON body, if any."""

    method: str
    path: str
    body: object


@dataclass(frozen=True)
class Answer:
    """One scripted answer: a status and a body sent verbatim."""

    status: int
    body: str
    content_type: str


def unit_vector(text: str) -> list[float]:
    """A deterministic unit-length vector of eight floats for one input text."""
    raw = [byte + 1.0 for byte in hashlib.sha256(text.encode()).digest()[:8]]
    norm = math.sqrt(sum(value * value for value in raw))
    return [value / norm for value in raw]


def count_words_and_special_tokens(text: str) -> int:
    """A stand-in for a model's own tokenizer: one token per whitespace-separated word, plus the two
    special tokens a BERT-style tokenizer adds around every input."""
    return len(text.split()) + 2


class ProviderStub:
    """An OpenAI-compatible provider on a free loopback port. base_url is its API root."""

    def __init__(self) -> None:
        self.received: list[Received] = []
        self._scripts: dict[str, deque[Answer]] = {endpoint: deque() for endpoint in ENDPOINTS.values()}
        self._lock = threading.Lock()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _handler_for(self))
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self.base_url = f"http://127.0.0.1:{self._server.server_address[1]}{API_ROOT}"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()

    def answer(self, endpoint: str, status: int, body: str, *, times: int = 1, content_type: str = "application/json"):
        """Script the next `times` answers of an endpoint ("embeddings", "chat/completions" or
        "credits"): a status and a body sent verbatim."""
        with self._lock:
            self._scripts[endpoint].extend([Answer(status, body, content_type)] * times)

    def answer_embeddings(
        self, vectors: list[list[float]], *, cost: float | None, tokens: int = 4, times: int = 1
    ) -> None:
        """Script a successful embeddings answer, one vector per input text, with usage of tokens in
        all, priced at cost; a cost of None leaves usage.cost out, as a provider that does not price
        its replies does."""
        usage: dict[str, float] = {"prompt_tokens": tokens, "total_tokens": tokens}
        if cost is not None:
            usage["cost"] = cost
        payload = {
            "object": "list",
            "data": [
                {"object": "embedding", "index": index, "embedding": vector} for index, vector in enumerate(vectors)
            ],
            "model": EMBEDDING_MODEL,
            "usage": usage,
        }
        self.answer("embeddings", 200, json.dumps(payload), times=times)

    def answer_completion(self, content: str, *, cost: float, times: int = 1) -> None:
        """Script a successful chat completion answering with content, priced at cost."""
        payload = {
            "id": "gen-1762905600-stub",
            "provider": "DeepInfra",
            "model": CHAT_MODEL,
            "object": "chat.completion",
            "created": 1762905600,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": content},
                }
            ],
            "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15, "cost": cost},
        }
        self.answer("chat/completions", 200, json.dumps(payload), times=times)

    def answer_credits(self, total_credits: float, total_usage: float) -> None:
        """Script one answer of OpenRouter's credits endpoint."""
        payload = {"data": {"total_credits": total_credits, "total_usage": total_usage}}
        self.answer("credits", 200, json.dumps(payload))

    def respond(self, method: str, path: str, raw: bytes) -> Answer:
        body = json.loads(raw) if raw else None
        endpoint = ENDPOINTS.get((method, path))
        with self._lock:
            self.received.append(Received(method, path, body))
            script = self._scripts.get(endpoint)
            scripted = script.popleft() if script else None
        if scripted is not None:
            return scripted
        if endpoint == "embeddings":
            return _embeddings_for(body)
        unhandled = {"error": {"message": f"no answer scripted for {method} {path}", "code": 404}}
        return Answer(404, json.dumps(unhandled), "application/json")


def _embeddings_for(body) -> Answer:
    """The unscripted embeddings answer: one unit vector per input text, in input order."""
    inputs = body["input"]
    texts = [inputs] if isinstance(inputs, str) else inputs
    tokens = sum(len(text.split()) for text in texts)
    payload = {
        "object": "list",
        "data": [
            {"object": "embedding", "index": index, "embedding": unit_vector(text)} for index, text in enumerate(texts)
        ],
        "model": body.get("model", EMBEDDING_MODEL),
        "usage": {"prompt_tokens": tokens, "total_tokens": tokens},
    }
    return Answer(200, json.dumps(payload), "application/json")


def _handler_for(stub: ProviderStub):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._reply("GET")

        def do_POST(self) -> None:
            self._reply("POST")

        def _reply(self, method: str) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            answer = stub.respond(method, self.path, self.rfile.read(length))
            encoded = answer.body.encode()
            self.send_response(answer.status)
            self.send_header("Content-Type", answer.content_type)
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, format, *args) -> None:
            return None

    return Handler


@pytest.fixture(name="make_provider_stub", scope="session")
def make_provider_stub_fixture():
    """ProviderStub, for a fixture of another scope than one test: call it for a stub, start() it, and
    stop() it when done."""
    return ProviderStub


@pytest.fixture
def provider_stub():
    """A provider stub serving on a free loopback port for one test."""
    stub = ProviderStub()
    stub.start()
    yield stub
    stub.stop()


@pytest.fixture
def faulty_endpoint():
    """Build a started wire-fault endpoint from the actions given, one per attempt (tests/wire_faults.py)."""
    started = []

    def build(*script):
        endpoint = FaultyEndpoint(script)
        endpoint.start()
        started.append(endpoint)
        return endpoint

    yield build
    for endpoint in started:
        endpoint.stop()


@pytest.fixture
def embedder_arguments(provider_stub):
    """The keyword arguments of an HTTP embedder bound for the stub, routing excepted: every test
    states the routing it means, and the provider when the embedder comes from the client factory."""
    return {
        "base_url": provider_stub.base_url,
        "api_key": "sk-or-v1-stub",
        "model": EMBEDDING_MODEL,
        "revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "input_limit": 8191,
        "prefixes": {"document": "passage: ", "query": "query: "},
        "token_counter": count_words_and_special_tokens,
    }


@pytest.fixture
def llm_arguments(provider_stub):
    """The keyword arguments of an LLM client bound for the stub, routing and provider excepted."""
    return {"base_url": provider_stub.base_url, "api_key": "sk-or-v1-stub", "model": CHAT_MODEL}
