"""Shared by every test directory: the data contracts the two packages list, how a test reads the
version the code declares for one (each subclass declares its version as the schema_version default),
the one deterministic embedder for open text, and the local bge-small-en-v1.5 embedder, and the built
corpus.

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
operation is the subtree /paths/<path>/<method>; the hits cover it when one of their pointers is the
operation, lies inside it, or contains it, because a minimal set names a wholly covered subtree by its
root. They are written from RFC 6901 and that definition of cover rather than taken from a helper of the
product or evaluation package, so a slip the code under test shares with such a helper cannot pass. Tests
and directory conftests get them through fixtures, as they get read_version. Loading a document the way it
enters the adapter (the loader, named by its path relative to a root, then the adapter) is shared the same
way, as build_loaded.

Temporary git repositories, run directories and run endings are shared by the run tests (tests/runs),
which check when a recorded run may start and what a finished run writes.

The run gate reads git in the repository it is given, and a recorded run reads the corpus checksum
list there, so each test builds its own repository through git itself: an integration branch named
`development`, a .gitignore that ignores the corpus data directory the way the pinned corpus is
ignored, and the corpus checksum list at eval/corpus/SHA256SUMS. Git runs with no global or system
configuration, a fixed identity, a pinned commit date and a ceiling at the test's temporary directory,
all set in the environment so the code under test runs git the same way, and neither the machine's git
settings, the clock, nor a repository above the test reaches a result.

A ToyRepository method arranges one working tree, one HEAD position or one broken repository; the
tests choose among them in their parametrize tables.

The provider stub is shared by the remote-client tests (tests/remote). It stands in for the one
external service the clients call: an OpenAI-compatible provider on 127.0.0.1 at a free port, laid out
like OpenRouter's API, whose root is /api/v1 with /embeddings, /chat/completions and /credits beneath
it. No test reaches a hosted endpoint and none reads a real keys file. A test scripts the answers it
needs, in order, per endpoint, each in the full shape the provider sends; every request the stub
receives is recorded, so a test can assert that nothing was sent or how many attempts reached the
provider. An unscripted embeddings request is answered with one deterministic unit-length vector per
input text, so the embedder conformance suite can run against the stub; any other unscripted request is
answered 404 and fails the test that made it. `provider_stub` serves for one test; a fixture of another
scope builds its own through `make_provider_stub`.

The stub can also stand in for OpenRouter for several models at once. It then holds a standing answer
per requested model (a whole completion naming the model and the provider a test sets, its content
chosen by the request's last user turn, or a refusal sent every time), OpenRouter's endpoint listing
for a model at GET /api/v1/models/<author>/<slug>/endpoints, and a standing credits balance. A scripted
answer still goes first; a standing answer serves what no script does. A test that scripts a reply
itself builds its body with `build_completion_body`, and reads what a cost log holds with
`read_logged_costs`.

The wire-fault endpoint is shared by the remote-client tests that need a fault the provider stub cannot
make: a connection dropped or reset, or a reply cut short. It lives in tests/wire_faults.py, beside this
file, whose actions a test file imports for its parametrize tables; `faulty_endpoint` builds started
endpoints from those actions, one per attempt, and stops them when the test ends.

The network guard `no_hosted_endpoint` is shared too. It refuses every IPv4 and IPv6 connection the
test process opens. A directory switches it on for all of its tests (tests/retrieval), or a test
takes it by name (the GPU cache filler's upload tests). `refuse_off_loopback` is the same
guard with this machine's loopback let through, for tests served by the provider stub, and a fixture
of a wider scope raises the guard itself through `refuse_connections`, which also returns the
addresses it refused, or through `refuse_off_loopback_with`, the same with the loopback let through.

Importing a Python file codegen writes is shared by the codegen and retriever tests: `import_file` imports one for
the length of a test and drops it from sys.modules after, and a fixture of a wider scope does the same through
`importing_files`, entered with a MonkeyPatch it holds.

A retriever built without an embedder ranks with bge-base and caches in the default cache directory.
`fake_default_embedder` keeps both out of every test that is not marked `realdata`. `default_loads` keeps each load of
the default embedder in a list, for a test that asks whether the embedding model was loaded.

The real-data tier is the plugin tests/tiers.py, loaded here.
"""

import contextlib
import csv
import ctypes
import gc
import hashlib
import importlib
import ipaddress
import json
import math
import re
import shutil
import socket
import subprocess
import sys
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from wire_faults import FaultyEndpoint

from jsonrag import contracts as product_contracts
from jsonrag import retriever as product_retriever
from jsonrag.loader import load
from jsonrag.local_embedder import LocalEmbedder
from jsonrag.openapi import OpenApiAdapter
from jsonrag.protocols import Embedder
from jsonrag_eval import contracts as evaluation_contracts

pytest_plugins = ["tiers", "suite_checks"]

DATA_CONTRACTS = (*product_contracts.CONTRACTS, *evaluation_contracts.CONTRACTS)

# Version changes a reader refuses while the code is at 0.x (another major, or any part while at 0.x),
# as (dotted part, step) for move_version_part.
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


try:
    MALLOC_TRIM = ctypes.CDLL("libc.so.6").malloc_trim
except (OSError, AttributeError):
    MALLOC_TRIM = None
TRIM_ABOVE_PAGES = (1 << 30) // 4096


def resident_pages():
    """This process's resident set in pages, from /proc; 0 where /proc is absent."""
    try:
        return int(Path("/proc/self/statm").read_text().split()[1])
    except (OSError, IndexError, ValueError):
        return 0


@pytest.hookimpl(trylast=True)
def pytest_runtest_teardown(item, nextitem):
    """Between test modules, once the process holds more than 1 GiB, collect and hand freed memory back to the OS.

    glibc keeps freed pages resident, so a worker that ran several heavy modules held them all and xdist workers ran
    the machine out of memory. Runs after the module's fixtures are torn down (trylast)."""
    if MALLOC_TRIM is None or getattr(nextitem, "module", None) is getattr(item, "module", None):
        return
    if resident_pages() > TRIM_ABOVE_PAGES:
        gc.collect()
        MALLOC_TRIM(0)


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


def is_on_loopback(address):
    """Whether a socket address names this machine's loopback: 127.0.0.0/8, ::1 or localhost."""
    host = str(address[0]).split("%")[0]
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def refuse_connections(patch, allows=lambda _address: False):
    """Refuse, for as long as patch holds, every IPv4 and IPv6 connection to an address `allows` does not
    accept, noting each refused address in the list returned; by default no address is accepted. A
    refused connection raises HostedEndpointCalled."""
    attempts = []
    network_families = (socket.AF_INET, socket.AF_INET6)

    def guard(original):
        def attempt(sock, address):
            if sock.family in network_families and not allows(address):
                attempts.append(address)
                raise HostedEndpointCalled(f"a test tried to reach the hosted endpoint {address!r}")
            return original(sock, address)

        return attempt

    patch.setattr(socket.socket, "connect", guard(socket.socket.connect))
    patch.setattr(socket.socket, "connect_ex", guard(socket.socket.connect_ex))
    return attempts


@pytest.fixture(name="refuse_connections", scope="session")
def refuse_connections_fixture():
    """refuse_connections, for a fixture of another scope than one test: call it with a MonkeyPatch it
    holds for as long as the guard should stand, and read the refused addresses from the list it returns."""
    return refuse_connections


@pytest.fixture
def no_hosted_endpoint(monkeypatch):
    """Refuses every IPv4 and IPv6 connection for the length of one test, and returns the exception a
    refused connection raises."""
    refuse_connections(monkeypatch)
    return HostedEndpointCalled


@pytest.fixture
def refuse_off_loopback(monkeypatch):
    """Refuses every IPv4 and IPv6 connection to an address off this machine's loopback for the length of
    one test, so a test served by the provider stub reaches it and nothing else; returns the exception a
    refused connection raises."""
    refuse_connections(monkeypatch, allows=is_on_loopback)
    return HostedEndpointCalled


@pytest.fixture(name="refuse_off_loopback_with", scope="session")
def off_loopback_refusal_fixture():
    """refuse_off_loopback, for a fixture of another scope than one test: call it with a MonkeyPatch it holds for as
    long as the guard should stand, and read the refused addresses from the list it returns."""
    return partial(refuse_connections, allows=is_on_loopback)


@contextlib.contextmanager
def importing_files(patch):
    """Import Python files by their names, the way a caller with their directory on the path does: each directory is
    put on the path through patch, and every module imported is dropped from sys.modules when the block ends."""
    imported = []

    def load(path):
        patch.syspath_prepend(str(path.parent))
        imported.append(path.stem)
        return importlib.import_module(path.stem)

    try:
        yield load
    finally:
        for name in imported:
            sys.modules.pop(name, None)


@pytest.fixture
def import_file(monkeypatch):
    """Import a Python file by its name, the way a caller with its directory on the path does."""
    with importing_files(monkeypatch) as load:
        yield load


@pytest.fixture(name="importing_files", scope="session")
def importing_files_fixture():
    """importing_files, for a fixture of another scope than one test: enter it with a MonkeyPatch the fixture holds for
    as long as the modules should stay imported, and import with the function it gives."""
    return importing_files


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


@pytest.fixture(name="make_hash_embedder", scope="session")
def make_hash_embedder_fixture():
    """The class of hash_embedder, for a fixture of another scope than one test: call it for an embedder."""
    return _HashEmbedder


REAL_DEFAULTS = {
    "load_default_embedder": product_retriever.load_default_embedder,
    "DEFAULT_CACHE_DIRECTORY": product_retriever.DEFAULT_CACHE_DIRECTORY,
}


def replace_defaults(patch, defaults):
    for name, value in defaults.items():
        patch.setattr(product_retriever, name, value)


@pytest.fixture(scope="session")
def fake_defaults(tmp_path_factory):
    """The hash embedder and a temporary cache directory, under the names of the defaults they stand in for."""
    directory = tmp_path_factory.mktemp("default-embedding-cache")
    return {"load_default_embedder": _HashEmbedder, "DEFAULT_CACHE_DIRECTORY": directory}


@pytest.fixture(scope="module", autouse=True)
def fake_default_embedder(request, fake_defaults):
    """A retriever built without an embedder gets the hash embedder and a temporary cache, never bge-base and the
    default cache directory. It is module-scoped because module-scoped fixtures build retrievers too, and they are set
    up before any fixture of one test.

    The way out is the `realdata` marker: a marked module is left on the real defaults, and real_default_embedder gives
    them back to a marked test of another module. Such a test passes its embedder and cache directory, or means the real
    default."""
    with pytest.MonkeyPatch.context() as patch:
        if request.node.get_closest_marker("realdata") is None:
            replace_defaults(patch, fake_defaults)
        yield


@pytest.fixture(autouse=True)
def real_default_embedder(request, fake_default_embedder):
    """The real defaults for a test marked `realdata`, whatever its module (see fake_default_embedder)."""
    with pytest.MonkeyPatch.context() as patch:
        if request.node.get_closest_marker("realdata") is not None:
            replace_defaults(patch, REAL_DEFAULTS)
        yield


@pytest.fixture
def default_loads(hash_embedder, monkeypatch):
    """Every load of the default embedder for the length of one test, kept in the list returned. A load gets the hash
    embedder. A test reads from it whether a build, a load or a query loaded the embedding model."""
    loads = []

    def load(*arguments, **options):
        loads.append((arguments, options))
        return hash_embedder

    monkeypatch.setattr(product_retriever, "load_default_embedder", load)
    return loads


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
# The content of a standing answer to a user turn a test gave no content for: no grader of a request
# accepts it.
UNSCRIPTED_CONTENT = "not json"
LISTED_ENDPOINTS = re.compile(rf"{API_ROOT}/models/(?P<model>.+)/endpoints")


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
    """An OpenAI-compatible provider on a free loopback port. base_url is its API root. `user_agents` has the
    User-Agent header of each request, None for a request without one."""

    def __init__(self) -> None:
        self.received: list[Received] = []
        self.user_agents: list[str | None] = []
        self._scripts: dict[str, deque[Answer]] = {endpoint: deque() for endpoint in ENDPOINTS.values()}
        self._models: dict[str, Callable[[dict], Answer]] = {}
        self._listings: dict[str, str] = {}
        self._balance: str | None = None
        self._lock = threading.Lock()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _handler_for(self))
        self._thread = threading.Thread(target=lambda: self._server.serve_forever(poll_interval=0.01), daemon=True)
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

    def answer_completion(
        self,
        content: str,
        *,
        cost: float,
        times: int = 1,
        model: str = CHAT_MODEL,
        provider: str = "DeepInfra",
    ) -> None:
        """Script a successful chat completion answering with content, priced at cost, reporting model
        and provider as the ones that served it."""
        body = build_completion_body(content, model=model, provider=provider, cost=cost)
        self.answer("chat/completions", 200, body, times=times)

    def answer_credits(self, total_credits: float, total_usage: float) -> None:
        """Script one answer of OpenRouter's credits endpoint."""
        payload = {"data": {"total_credits": total_credits, "total_usage": total_usage}}
        self.answer("credits", 200, json.dumps(payload))

    def answer_model(
        self,
        model: str,
        *,
        provider: str,
        contents: dict[str, str] | None = None,
        output_tokens: int = 3,
        reasoning_tokens: int | None = None,
        cost: float = 0.0,
    ) -> None:
        """Answer every chat completion request for model that no script answers with a whole completion
        reporting model and provider: its content is contents' entry for the request's last user turn, or
        UNSCRIPTED_CONTENT; its usage reports 12 prompt tokens, output_tokens completion tokens
        (reasoning_tokens of them reasoning, when given) and cost. Replaces the model's standing answer."""
        replies = dict(contents or {})

        def build(request):
            users = [message["content"] for message in request["messages"] if message["role"] == "user"]
            content = replies.get(users[-1] if users else "", UNSCRIPTED_CONTENT)
            body = build_completion_body(
                content,
                model=model,
                provider=provider,
                cost=cost,
                output_tokens=output_tokens,
                reasoning_tokens=reasoning_tokens,
            )
            return Answer(200, body, "application/json")

        with self._lock:
            self._models[model] = build

    def refuse_model(self, model: str, status: int, body: str) -> None:
        """Answer every chat completion request for model that no script answers with status and body,
        sent verbatim. Replaces the model's standing answer."""
        with self._lock:
            self._models[model] = lambda request: Answer(status, body, "application/json")

    def list_endpoints(self, model: str, *endpoints: tuple[str, str | None, float, float]) -> None:
        """Answer GET /api/v1/models/<model>/endpoints with OpenRouter's listing of the model's endpoints,
        each given as (provider name, quantization, prompt price, completion price) in USD per token, in
        the order given, every field OpenRouter documents."""
        payload = {
            "data": {
                "id": model,
                "name": model,
                "created": 1762905600,
                "description": "A model served through the stub.",
                "architecture": {
                    "tokenizer": "Other",
                    "instruct_type": None,
                    "modality": "text->text",
                    "input_modalities": ["text"],
                    "output_modalities": ["text"],
                },
                "endpoints": [build_listed_endpoint(model, *endpoint) for endpoint in endpoints],
            }
        }
        with self._lock:
            self._listings[model] = json.dumps(payload)

    def answer_credits_always(self, total_credits: float, total_usage: float) -> None:
        """Answer every credits request that no script answers with the balance given."""
        with self._lock:
            self._balance = json.dumps({"data": {"total_credits": total_credits, "total_usage": total_usage}})

    def read_chat_requests(self) -> list:
        """The JSON body of each chat completion request the stub received, in the order received."""
        with self._lock:
            return [
                received.body
                for received in self.received
                if (received.method, received.path) == ("POST", f"{API_ROOT}/chat/completions")
            ]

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
        standing = self._find_standing_answer(method, path, endpoint, body)
        if standing is not None:
            return standing
        unhandled = {"error": {"message": f"no answer scripted for {method} {path}", "code": 404}}
        return Answer(404, json.dumps(unhandled), "application/json")

    def _find_standing_answer(self, method: str, path: str, endpoint: str | None, body) -> Answer | None:
        """The standing answer to a request no script answers, or None when there is none."""
        listed = LISTED_ENDPOINTS.fullmatch(path)
        with self._lock:
            model_answer = self._models.get(body.get("model")) if isinstance(body, dict) else None
            listing = self._listings.get(listed.group("model")) if method == "GET" and listed else None
            balance = self._balance
        if endpoint == "chat/completions" and model_answer is not None:
            return model_answer(body)
        if endpoint == "credits" and balance is not None:
            return Answer(200, balance, "application/json")
        if listing is not None:
            return Answer(200, listing, "application/json")
        return None


def build_completion_body(
    content: str,
    *,
    model: str,
    provider: str,
    cost: float,
    output_tokens: int = 3,
    reasoning_tokens: int | None = None,
    finish_reason: str = "stop",
) -> str:
    """A whole OpenRouter chat completion answering with content, reporting model and provider as the ones
    that served it and finish_reason as why the reply ended; its usage reports 12 prompt tokens,
    output_tokens completion tokens, with completion_tokens_details naming reasoning_tokens when given, and
    cost."""
    usage: dict[str, object] = {
        "prompt_tokens": 12,
        "completion_tokens": output_tokens,
        "total_tokens": 12 + output_tokens,
        "cost": cost,
    }
    if reasoning_tokens is not None:
        usage["completion_tokens_details"] = {"reasoning_tokens": reasoning_tokens}
    payload = {
        "id": "gen-1762905600-stub",
        "provider": provider,
        "model": model,
        "object": "chat.completion",
        "created": 1762905600,
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": usage,
    }
    return json.dumps(payload)


@pytest.fixture(name="build_completion_body", scope="session")
def build_completion_body_fixture():
    """build_completion_body, for tests that script a reply themselves: a whole chat completion's JSON text."""
    return build_completion_body


def read_logged_costs(path):
    """The costs the cost log at path holds, in the order they were appended: it is a tab-separated file with a
    cost_usd column."""
    with path.open(newline="", encoding="utf-8") as log:
        return [float(row["cost_usd"]) for row in csv.DictReader(log, delimiter="\t")]


@pytest.fixture(name="read_logged_costs", scope="session")
def read_logged_costs_fixture():
    """read_logged_costs, for tests: the costs a cost log holds, in the order appended."""
    return read_logged_costs


def build_listed_endpoint(model, provider, quantization, prompt, completion):
    """One endpoint of OpenRouter's listing of a model, every field it documents, prices in USD per token."""
    return {
        "name": f"{provider} | {model}",
        "model_name": model,
        "context_length": 131072,
        "pricing": {
            "prompt": prompt,
            "completion": completion,
            "request": 0.0,
            "image": 0.0,
            "web_search": 0.0,
            "internal_reasoning": 0.0,
        },
        "provider_name": provider,
        "tag": provider.lower(),
        "quantization": quantization,
        "max_completion_tokens": 32768,
        "max_prompt_tokens": None,
        "supported_parameters": ["max_tokens", "temperature", "seed", "reasoning", "include_reasoning"],
        "status": 0,
        "uptime_last_30m": 99.5,
        "supports_implicit_caching": False,
    }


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
            stub.user_agents.append(self.headers.get("User-Agent"))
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
