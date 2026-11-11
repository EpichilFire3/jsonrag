"""Shared harness for the P1 retriever tests (.spec/p1-retrieval-build.md, Behaviour 6 and 8).

The dense retriever's one external boundary is the embedder contract, so the two embedders below are
the only fakes: deterministic, complete implementations of jsonrag.protocols.Embedder. The four
retrievers are built from the card's classes exactly as Behaviour 6 defines them: bm25-default is
BM25 with the library's default tokenizer, bm25-ident is BM25 with the identifier tokenizer, dense is
brute-force cosine over the embedder's vectors, and hybrid fuses dense and bm25-ident.

Every test in this directory runs behind a network guard: the tests call no hosted endpoint (ticket
criterion 10).
"""

import hashlib
import socket
from types import SimpleNamespace

import numpy as np
import pytest

from jsonrag.protocols import Embedder
from jsonrag.provisional import Entry
from p1_retrieval.retrievers import (
    Bm25Retriever,
    DenseRetriever,
    HybridRetriever,
    split_identifiers,
    tokenize_default,
)


class HostedEndpointCalled(BaseException):
    """A test tried to open a network connection off this machine. A BaseException, so no library's
    `except Exception` fallback can swallow it."""


@pytest.fixture(autouse=True)
def no_hosted_endpoint(monkeypatch):
    """Refuses every IPv4 and IPv6 connection for the length of each test, and returns the exception a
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


class _TableEmbedder(Embedder):
    """Deterministic and sync-only: the vector of each text is read from a table the test writes,
    whatever the input mode. A text outside the table is a KeyError, never a made-up vector. aembed
    is the contract's default."""

    def __init__(self, vectors: dict[str, tuple[float, ...]]) -> None:
        self._vectors = {text: tuple(float(component) for component in row) for text, row in vectors.items()}
        self._width = len(next(iter(self._vectors.values())))

    @property
    def model(self) -> str:
        return "test/table-embedder"

    @property
    def revision(self) -> str:
        return "2222222222222222222222222222222222222222"

    @property
    def input_limit(self) -> int:
        return 512

    def count_tokens(self, texts, mode):
        return [len(text.split()) + 2 for text in texts]

    def embed(self, texts, mode):
        rows = [self._vectors[text] for text in texts]
        return np.array(rows, dtype=np.float32).reshape(len(texts), self._width)


class _HashEmbedder(Embedder):
    """Deterministic and sync-only, for any text: one unit-length float32 row per text, derived from
    the sha256 of the mode and the text. aembed is the contract's default."""

    @property
    def model(self) -> str:
        return "test/hash-embedder"

    @property
    def revision(self) -> str:
        return "3333333333333333333333333333333333333333"

    @property
    def input_limit(self) -> int:
        return 512

    def count_tokens(self, texts, mode):
        return [len(f"{mode}: {text}".split()) + 2 for text in texts]

    def embed(self, texts, mode):
        rows = np.zeros((len(texts), 8), dtype=np.float32)
        for row, text in zip(rows, texts, strict=True):
            digest = hashlib.sha256(f"{mode}: {text}".encode()).digest()
            row[:] = np.frombuffer(digest[:8], dtype=np.uint8).astype(np.float32) + 1.0
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)


@pytest.fixture
def table_embedder():
    """Builds an embedder from a table of text to vector."""
    return _TableEmbedder


@pytest.fixture
def hash_embedder():
    """An embedder for any text."""
    return _HashEmbedder()


_BUILDERS = {
    "bm25-default": lambda embedder: Bm25Retriever(tokenize_default),
    "bm25-ident": lambda embedder: Bm25Retriever(split_identifiers),
    "dense": lambda embedder: DenseRetriever(embedder),
    "hybrid": lambda embedder: HybridRetriever(DenseRetriever(embedder), Bm25Retriever(split_identifiers)),
}


@pytest.fixture(params=list(_BUILDERS), ids=list(_BUILDERS))
def retriever_name(request):
    """Each of the card's four retrievers. A test that needs a literal per retriever overrides this
    by parametrising retriever_name itself."""
    return request.param


@pytest.fixture
def build_retriever(retriever_name):
    """Builds the named retriever from an embedder; only dense and hybrid read the embedder."""
    return _BUILDERS[retriever_name]


# Four single-view entries and one query whose rankings are known by hand.
#
# BM25: each entry is six words long and holds exactly one query word, a different one, so every
# query word has the same document frequency (1 of 4) and the same weight, and term frequency decides:
# payout x4 (entry 2), ledger x3 (entry 3), refund x2 (entry 1), invoice x1 (entry 0), giving
# [2, 3, 1, 0]. The default and identifier tokenizers read these plain lower-case words alike.
#
# Dense: cosine to the query vector (1, 0, 0): entry 1 is 1, entry 3 is 0.7071, entry 0 is 1/3,
# entry 2 is 0, giving [1, 3, 0, 2].
#
# Hybrid, with rank counted from 1: entry 0 is 1/(60+3) + 1/(60+4), entry 1 is 1/(60+1) + 1/(60+3),
# entry 2 is 1/(60+4) + 1/(60+1), entry 3 is 1/(60+2) + 1/(60+2), giving [1, 3, 2, 0].

RANKED_QUERY = "invoice refund payout ledger"
RANKED_TEXTS = (
    "invoice amber birch cedar dune ember",
    "refund refund fjord grove heron iris",
    "payout payout payout payout jade kelp",
    "ledger ledger ledger lotus maple nectar",
)
RANKED_VECTORS = {
    RANKED_QUERY: (1.0, 0.0, 0.0),
    RANKED_TEXTS[0]: (1.0, 2.0, 2.0),
    RANKED_TEXTS[1]: (2.0, 0.0, 0.0),
    RANKED_TEXTS[2]: (0.0, 0.0, 5.0),
    RANKED_TEXTS[3]: (1.0, 1.0, 0.0),
}


@pytest.fixture
def ranked_corpus():
    """The query, the four entries and an embedder over them, as described above."""
    return SimpleNamespace(
        query=RANKED_QUERY,
        entries=[Entry(texts=(text,), filterable={}) for text in RANKED_TEXTS],
        embedder=_TableEmbedder(RANKED_VECTORS),
    )
