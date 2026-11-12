"""Shared by every test directory: the data contracts the two packages list, how a test reads the
version the code declares for one (.spec/p1-harness-core.md, requirement 10: each subclass declares
its version as the schema_version default), the one deterministic embedder for open text, and the
local bge-small-en-v1.5 embedder.

A test that takes `data_contract` runs once per data contract the two packages list, so a contract
added to either package's CONTRACTS joins every such test without an edit here. The deterministic
embedder is an implementation of jsonrag.protocols.Embedder, the external boundary a dense retriever
reads, that embeds any text without a model. The local embedder runs bge-small-en-v1.5 on the CPU
provider and is built once per session, because building its ONNX session is the expensive part and no
test changes an embedder; the embedding and chunking tests both read it.
"""

import hashlib

import numpy as np
import pytest

from jsonrag import contracts as product_contracts
from jsonrag.local_embedder import LocalEmbedder
from jsonrag.protocols import Embedder
from jsonrag_eval import contracts as evaluation_contracts

DATA_CONTRACTS = (*product_contracts.CONTRACTS, *evaluation_contracts.CONTRACTS)


def pytest_generate_tests(metafunc):
    if "data_contract" in metafunc.fixturenames:
        metafunc.parametrize(
            "data_contract",
            DATA_CONTRACTS,
            ids=[contract.__name__ for contract in DATA_CONTRACTS],
        )


def read_version(contract):
    """The version the code declares for a data contract: the default of its schema_version field."""
    return contract.model_fields["schema_version"].default


@pytest.fixture(name="read_version")
def read_version_fixture():
    """read_version, for tests and for the fixtures that build payloads."""
    return read_version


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
