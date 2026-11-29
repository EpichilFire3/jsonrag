"""Shared by the run-control tests (.epf3/spec/p3-agent-card.md, requirements 37, 40, 41, 46, 47 and 51; Addendum 1,
requirement 70): a clock the test sets, the drift check's arrangement, the injected run-start checks and one long
step.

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
from jsonrag.run_start import check_drift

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


@pytest.fixture
def moved_drift(drift_arrangement):
    """A drift check that fails: two cached unit axes, one re-embedded unchanged (`held`) and one turned to a cosine of
    0.998 (sine 0.063214), under the 0.999 floor, from its cached row (`moved`). `check` runs the real drift check over them."""
    held, moved = "GET /owners", "GET /pets/{petId}"
    arranged = drift_arrangement(
        {held: [1.0, 0.0, 0.0], moved: [0.0, 1.0, 0.0]},
        {held: [1.0, 0.0, 0.0], moved: [0.063214, 0.998, 0.0]},
    )

    def check():
        check_drift(arranged.embedder, arranged.cache, arranged.texts, "document")

    return SimpleNamespace(check=check, held=held, moved=moved)


@pytest.fixture
def run_start_checks():
    """Build the three injected run-start checks, each noting in `ran` that it ran: corpus verification returning
    `problems`, a balance read returning `balance`, and a drift check that passes."""

    def build(ran, problems=(), balance=10.0):
        def verify_corpus():
            ran.append("corpus")
            return list(problems)

        def read_balance():
            ran.append("balance")
            return balance

        def run_drift_check():
            ran.append("drift")

        return {"verify_corpus": verify_corpus, "read_balance": read_balance, "run_drift_check": run_drift_check}

    return build


@pytest.fixture
def take_a_long_step():
    """One long step of local work that reports no progress: an unbroken pure-Python loop, long enough that only a
    watchdog's interrupt ends it early."""

    def step():
        total = 0
        for number in range(300_000_000):
            total += number
        return total

    return step
