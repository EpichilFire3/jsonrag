"""Shared harness for the P1 retriever tests (.spec/p1-retrieval-build.md, Behaviour 6 and 8).

The dense retriever's one external boundary is the embedder contract, so the embedders are the only
fakes: the table embedder below, and tests/conftest.py's hash embedder for open text. The four
retrievers are the card's levels, each built fresh through p1_retrieval.retrievers.build_retriever.

Every test in this directory runs behind a network guard: the tests call no hosted endpoint (ticket
criterion 10).
"""

import socket
from types import SimpleNamespace

import numpy as np
import pytest

from jsonrag.protocols import Embedder
from jsonrag.provisional import Entry
from p1_retrieval.retrievers import RETRIEVER_LEVELS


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


@pytest.fixture
def table_embedder():
    """Builds an embedder from a table of text to vector."""
    return _TableEmbedder


@pytest.fixture(params=RETRIEVER_LEVELS, ids=list(RETRIEVER_LEVELS))
def retriever_level(request):
    """Each of the card's four retriever levels. A test that needs a literal per level overrides this
    by parametrising retriever_level itself."""
    return request.param


# Four single-view entries and one query whose rankings are known by hand.
#
# BM25: each entry is six words long, none of them a stopword, and holds exactly one query word, a
# different one, so every query word has the same document frequency (1 of 4) and the same weight,
# and term frequency decides: payout x4 (entry 2), ledger x3 (entry 3), refund x2 (entry 1), invoice
# x1 (entry 0), giving [2, 3, 1, 0]. The default and identifier tokenizers read these plain lower-case
# words alike.
#
# Dense: cosine to the query vector (1, 0, 0): entry 1 is 1, entry 3 is 0.7071, entry 0 is 1/3,
# entry 2 is 0, giving [1, 3, 0, 2].
#
# Hybrid, with rank counted from 1: entry 0 is 1/(60+3) + 1/(60+4), entry 1 is 1/(60+1) + 1/(60+3),
# entry 2 is 1/(60+4) + 1/(60+1), entry 3 is 1/(60+2) + 1/(60+2), giving [1, 3, 2, 0]. Every entry
# matches a query word, so each takes a term from both lists.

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
