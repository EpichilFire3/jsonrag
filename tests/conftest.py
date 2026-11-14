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
"""

import hashlib
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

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
