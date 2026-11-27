"""Shared by the run-control tests (.epf3/spec/p3-agent-card.md, requirements 37, 40, 41, 46, 47 and 51; Addendum 1,
requirement 70): a clock the test sets, and the drift check's arrangement.

The clock reads whatever the test last set, in seconds, so no test waits for time to pass. The stage limits, the
preflight and the run-start checks take it through their `clock` keyword, the one boundary of time the surface
declares.

The drift check's arrangement is a 3-large embedder at the endpoint's name and a real file cache in the test's own
directory. The embedder is the external boundary (jsonrag.protocols.Embedder): it answers each text with the row the
test gives as the re-embedding, so the test decides which texts moved. The cache is the product's own
FileEmbeddingCache, filled through its public put under make_cache_key with the rows the test gives as cached. Its
revision is "openrouter-api", the name the card says the cache key carries in place of an immutable revision.
"""

from types import SimpleNamespace

import numpy as np
import pytest

from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key
from jsonrag.protocols import Embedder

LARGE_MODEL = "openai/text-embedding-3-large"
LARGE_REVISION = "openrouter-api"


class SetClock:
    """A clock that reads the time the test last set, in seconds."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock():
    """A clock at 0 seconds that moves only when the test sets `now`."""
    return SetClock()


class _ReembeddingEmbedder(Embedder):
    """3-large as the endpoint serves it now: the row the test gave for each text. A text the test gave no row for
    is an error. aembed is the contract's default."""

    def __init__(self, rows) -> None:
        self._rows = rows

    @property
    def model(self) -> str:
        return LARGE_MODEL

    @property
    def revision(self) -> str:
        return LARGE_REVISION

    @property
    def input_limit(self) -> int:
        return 8191

    def count_tokens(self, texts, mode):
        return [len(text.split()) + 2 for text in texts]

    def embed(self, texts, mode):
        return np.array([self._rows[text] for text in texts], dtype=np.float32)


@pytest.fixture
def drift_arrangement(tmp_path):
    """Build the drift check's inputs from `cached` and `now`, each a dict of text to row: a cache holding the cached
    rows under document mode, an embedder that re-embeds each text as its row in `now`, and the texts, in the order
    of `cached`."""

    def build(cached, now):
        embedder = _ReembeddingEmbedder(now)
        cache = FileEmbeddingCache(tmp_path / "cache")
        texts = list(cached)
        keys = [make_cache_key(embedder, "document", text) for text in texts]
        cache.put(keys, np.array([cached[text] for text in texts], dtype=np.float32))
        return SimpleNamespace(embedder=embedder, cache=cache, texts=texts)

    return build
