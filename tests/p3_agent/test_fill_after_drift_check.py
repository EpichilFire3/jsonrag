"""Missing 3-large vectors are embedded after the drift check (.epf3/spec/p3-agent-card.md, Behaviour 42 and Run start 3
and 4; ticket #101 criterion 7; ledger ruling "drift check").

fill_after_drift_check re-embeds the drift texts and compares them with the cache; only when the check passes does each
retrieval embed the vectors its queries still lack. A failed drift check raises and nothing is embedded into a cache
whose model moved.

The embedder is the external boundary (jsonrag.protocols.Embedder): it answers each drift text with the row the test
gives as the re-embedding and every other text with one fixed unit row, and notes every text it is asked to embed, in
order. The cache is the product's own FileEmbeddingCache, filled through its public put under make_cache_key with the
cached rows, as the run-control drift tests fill it. A cached row is a unit axis; a re-embedded row is the same axis
turned to a cosine of 0.998 (sine 0.063214), under the 0.999 floor (Addendum 7), or left unchanged.

The drift texts are the only texts the embedder may be asked for when the check fails. The hand index is one document of
two small operations built through the real OpenAPI adapter, with one query on it.
"""

import copy

import numpy as np
import pytest

from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key
from jsonrag.openapi import OpenApiAdapter
from jsonrag.protocols import Embedder
from jsonrag.stage_limits import RunPaused
from jsonrag_eval.queries import GoldOp, Query
from p3_agent.stage_3a import CORE, HYBRID, Retrieval, fill_after_drift_check

LARGE_MODEL = "openai/text-embedding-3-large"
LARGE_REVISION = "openrouter-api"
NAME = "kennel-desk.json"
SHA = "4d5e6f7a8b9c0d1e4d5e6f7a8b9c0d1e4d5e6f7a8b9c0d1e4d5e6f7a8b9c0d1e"
HELD = "drift sample one"
MOVED = "drift sample two"
DRIFT_TEXTS = [HELD, MOVED]
CACHED = {HELD: [1.0, 0.0, 0.0], MOVED: [0.0, 1.0, 0.0]}
UNCHANGED = {HELD: [1.0, 0.0, 0.0], MOVED: [0.0, 1.0, 0.0]}
MOVED_ROWS = {HELD: [1.0, 0.0, 0.0], MOVED: [0.063214, 0.998, 0.0]}
OTHER_ROW = [0.6, 0.8, 0.0]

DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Kennel Desk", "version": "1.0.0"},
    "paths": {
        "/kennels": {
            "get": {
                "operationId": "listKennels",
                "summary": "List the kennels",
                "description": "Every kennel on record",
                "responses": {"200": {"description": "ok"}},
            },
            "post": {
                "operationId": "addKennel",
                "summary": "Add one kennel",
                "description": "Records a new kennel",
                "responses": {"201": {"description": "created"}},
            },
        }
    },
}

QUERY = Query(
    id="guru-0001",
    workload="w-guru",
    doc=NAME,
    style="llm",
    text="which call lists everything under /kennels",
    gold=(GoldOp(method="GET", path="/kennels", files=(NAME,), equivalents=()),),
    gold_pointer="/paths/~1kennels/get/description",
    author="annotator-1",
    scope=(NAME,),
    quartile=1,
)


class RecordingEmbedder(Embedder):
    """3-large as the endpoint serves it now: the row the test gave for each drift text, one fixed unit row for any
    other text, and a note of every text asked for, in order. aembed is the contract's default."""

    def __init__(self, rows):
        self._rows = rows
        self.embedded = []

    @property
    def model(self):
        return LARGE_MODEL

    @property
    def revision(self):
        return LARGE_REVISION

    @property
    def input_limit(self):
        return 8191

    def count_tokens(self, texts, mode):
        return [len(text.split()) + 2 for text in texts]

    def embed(self, texts, mode):
        self.embedded.extend(texts)
        return np.array([self._rows.get(text, OTHER_ROW) for text in texts], dtype=np.float32)


@pytest.fixture
def arrange(tmp_path):
    """Build the fill's inputs for the re-embedded rows given: the embedder, a cache holding the cached drift rows
    under document mode, and the two retrievals (the core and the hybrid cell) sharing them."""

    def build(rows):
        embedder = RecordingEmbedder(rows)
        cache = FileEmbeddingCache(tmp_path / "cache")
        keys = [make_cache_key(embedder, "document", text) for text in DRIFT_TEXTS]
        cache.put(keys, np.array([CACHED[text] for text in DRIFT_TEXTS], dtype=np.float32))
        graph = OpenApiAdapter().build(copy.deepcopy(DOCUMENT), NAME, SHA)
        retrievals = [Retrieval(cell, embedder, cache, {NAME: graph}.__getitem__) for cell in (CORE, HYBRID)]
        return embedder, cache, retrievals

    return build


def test_a_failed_drift_check_raises_and_embeds_nothing_but_the_drift_texts(arrange):
    embedder, cache, retrievals = arrange(MOVED_ROWS)
    with pytest.raises(RunPaused):
        fill_after_drift_check(embedder, cache, DRIFT_TEXTS, retrievals, [QUERY])
    assert sorted(embedder.embedded) == sorted(DRIFT_TEXTS)


def test_a_passed_drift_check_embeds_the_drift_texts_first_and_then_the_missing_vectors(arrange):
    embedder, cache, retrievals = arrange(UNCHANGED)
    fill_after_drift_check(embedder, cache, DRIFT_TEXTS, retrievals, [QUERY])
    head, tail = embedder.embedded[: len(DRIFT_TEXTS)], embedder.embedded[len(DRIFT_TEXTS) :]
    assert (sorted(head), len(tail) > 0) == (sorted(DRIFT_TEXTS), True)
