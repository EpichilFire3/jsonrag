"""Shared by every test directory: the data contracts the two packages list, how a test reads the
version the code declares for one (.spec/p1-harness-core.md, requirement 10: each subclass declares
its version as the schema_version default), and the one deterministic embedder for open text.

A test that takes `data_contract` runs once per data contract the two packages list, so a contract
added to either package's CONTRACTS joins every such test without an edit here. The embedder is an
implementation of jsonrag.protocols.Embedder, the external boundary a dense retriever reads, that
embeds any text without a model.

The network guard `no_hosted_endpoint` is shared too. It refuses every IPv4 and IPv6 connection the
test process opens. A directory switches it on for all of its tests (tests/retrieval), or a test
takes it by name (the GPU cache filler's upload tests).
"""

import hashlib
import socket

import numpy as np
import pytest

from jsonrag import contracts as product_contracts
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
