"""The product ships a conformance suite per contract, runnable against any implementation,
including experiment variants: a deliberately broken toy implementation fails it and a correct
one passes (.spec/p1-harness-core.md, requirement 28).

The toys below are experiment variants written outside the product package. Only the embedders
subclass their contract, because the default asynchronous embed is inherited (requirement 14);
the others implement their Protocol structurally.
"""

import hashlib

import numpy as np
import pytest

from jsonrag.conformance import (
    ConformanceError,
    check_adapter,
    check_cache,
    check_embedder,
    check_partition,
    check_retriever,
    check_text_builder,
)
from jsonrag.contracts import Segment, UnitGraph, UnitRecord
from jsonrag.protocols import Embedder
from jsonrag.provisional import Ranked

COLLECTION = "file:///corpus/postman/acme.postman_collection.json"
CANCELS_FOLDER = f"{COLLECTION}#/item/0/item/0"
CANCEL_REQUEST = f"{COLLECTION}#/item/0/item/0/item/0"

SAMPLE_TEXTS = ["list all pets", "cancel an authorised payment", "health check"]
SAMPLE_ENTRIES = [
    ["list all pets", "GET /pets"],
    ["cancel an authorised payment", "POST {{baseUrl}}/cancels"],
    ["health check", "GET {{baseUrl}}/health"],
]
SAMPLE_QUERIES = ["list the pets", "cancel a payment"]

_PREFIXES = {"document": "passage: ", "query": "query: "}


class _DictCache:
    """Correct: a content-addressed store held in one dict that every open of the store shares."""

    def __init__(self, store: dict) -> None:
        self._store = store

    def get(self, keys):
        return [self._copy(self._store.get(tuple(key))) for key in keys]

    def put(self, keys, vectors):
        pairs = list(zip(keys, np.asarray(vectors, dtype=np.float32), strict=True))
        for key, row in pairs:
            self._store[tuple(key)] = row.copy()

    @staticmethod
    def _copy(row):
        return None if row is None else row.copy()


class _ForgetfulCache:
    """Broken: put keeps nothing, so a key just put is still a miss."""

    def get(self, keys):
        return [None for _ in keys]

    def put(self, keys, vectors):
        return None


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


class _RowDroppingEmbedder(_HashEmbedder):
    """Broken: returns one row fewer than the texts it was given."""

    def embed(self, texts, mode):
        return super().embed(texts, mode)[:-1]


def _overlap(left: set, right: set) -> float:
    return len(left & right) / max(len(left | right), 1)


class _OverlapRetriever:
    """Correct: Jaccard word overlap with each entry's best text, best first, only inside the
    candidate set."""

    def __init__(self) -> None:
        self._entries: list[list[set]] = []

    def index(self, entries):
        self._entries = [[set(text.lower().split()) for text in entry] for entry in entries]

    def retrieve(self, query, k, *, candidates, explicit, extracted):
        words = set(query.lower().split())
        ranked = [
            Ranked(position=position, score=max((_overlap(words, text) for text in self._entries[position]), default=0.0))
            for position in sorted(set(candidates))
        ]
        return sorted(ranked, key=lambda hit: (-hit.score, hit.position))[: max(k, 0)]


class _CandidateBlindRetriever(_OverlapRetriever):
    """Broken: ranks every indexed entry whatever the candidate set says."""

    def retrieve(self, query, k, *, candidates, explicit, extracted):
        return super().retrieve(
            query,
            k,
            candidates=range(len(self._entries)),
            explicit=explicit,
            extracted=extracted,
        )


class _OneSegmentPerUnit:
    """Correct and family-agnostic: every unit of the graph becomes a segment of its own."""

    def partition(self, graph):
        return [Segment(units=(unit.id,), leaf=None) for unit in graph.units]


class _PhantomUnitPartition:
    """Broken: emits a segment naming a unit that is not in the graph."""

    def partition(self, graph):
        return [Segment(units=(f"{graph.document}#/no/such/unit",), leaf=None)]


class _DisplayNameTextBuilder:
    """Correct: one text per segment, the display names of its units read from the unit records."""

    def build(self, segment, graph):
        names = {unit.id: unit.display_name for unit in graph.units}
        return ["\n".join(names[unit_id] for unit_id in segment.units)]


class _SilentTextBuilder:
    """Broken: composes no text for any segment."""

    def build(self, segment, graph):
        return []


class _AdapterPointingOutsideTheDocument:
    """Broken: a Postman adapter whose one unit points at /item/9, which the collection lacks."""

    @property
    def family(self) -> str:
        return "postman"

    @property
    def filterable_keys(self) -> frozenset[str]:
        return frozenset({"method", "mode", "type"})

    @property
    def embeddable_keys(self) -> frozenset[str]:
        return frozenset({"name", "description"})

    @property
    def embeddable_precedence(self) -> tuple[str, ...]:
        return ("name", "description")

    def detect(self, document):
        declared = document.get("info", {}).get("schema", "")
        return "2.1.0" if declared.endswith("v2.1.0/collection.json") else None

    def build(self, document, uri, sha256):
        return UnitGraph(
            document=uri,
            sha256=sha256,
            units=(
                UnitRecord(
                    id=f"{uri}#/item/9",
                    type="request",
                    display_name="GET {{baseUrl}}/missing",
                    version="2.1.0",
                    parent=None,
                    children=(),
                    filterable={"/request/method": "GET"},
                    text={"/name": "Missing"},
                    other={},
                    inherited=(),
                    edges=(),
                    size=12,
                    position=None,
                ),
            ),
            diagnostics=(),
        )


def test_cache_suite_passes_a_correct_cache():
    store: dict = {}
    assert check_cache(lambda: _DictCache(store)) is None


def test_cache_suite_fails_a_cache_that_forgets_what_was_put():
    with pytest.raises(ConformanceError):
        check_cache(_ForgetfulCache)


def test_embedder_suite_passes_a_correct_sync_only_embedder():
    assert check_embedder(_HashEmbedder(), SAMPLE_TEXTS) is None


def test_embedder_suite_fails_an_embedder_that_drops_a_row():
    with pytest.raises(ConformanceError):
        check_embedder(_RowDroppingEmbedder(), SAMPLE_TEXTS)


def test_retriever_suite_passes_a_correct_retriever():
    assert check_retriever(_OverlapRetriever(), SAMPLE_ENTRIES, SAMPLE_QUERIES) is None


def test_retriever_suite_fails_a_retriever_that_ignores_the_candidate_set():
    with pytest.raises(ConformanceError):
        check_retriever(_CandidateBlindRetriever(), SAMPLE_ENTRIES, SAMPLE_QUERIES)


@pytest.mark.parametrize(
    "graph_payload",
    [
        pytest.param("postman_graph_payload", id="postman-collection"),
        pytest.param("openapi_graph_payload", id="openapi-document"),
    ],
)
def test_partition_suite_passes_a_family_agnostic_strategy(graph_payload, request):
    graph = UnitGraph.model_validate(request.getfixturevalue(graph_payload))
    assert check_partition(_OneSegmentPerUnit(), graph) is None


def test_partition_suite_fails_a_strategy_that_names_a_unit_outside_the_graph(postman_graph_payload):
    graph = UnitGraph.model_validate(postman_graph_payload)
    with pytest.raises(ConformanceError):
        check_partition(_PhantomUnitPartition(), graph)


def test_text_builder_suite_passes_a_correct_builder(postman_graph_payload):
    graph = UnitGraph.model_validate(postman_graph_payload)
    segments = [
        Segment(units=(CANCEL_REQUEST,), leaf=None),
        Segment(units=(CANCELS_FOLDER, CANCEL_REQUEST), leaf=None),
    ]
    assert check_text_builder(_DisplayNameTextBuilder(), graph, segments) is None


def test_text_builder_suite_fails_a_builder_that_composes_no_text(postman_graph_payload):
    graph = UnitGraph.model_validate(postman_graph_payload)
    segments = [Segment(units=(CANCEL_REQUEST,), leaf=None)]
    with pytest.raises(ConformanceError):
        check_text_builder(_SilentTextBuilder(), graph, segments)


def test_adapter_suite_fails_an_adapter_whose_units_point_outside_the_document(postman_collection):
    with pytest.raises(ConformanceError):
        check_adapter(_AdapterPointingOutsideTheDocument(), postman_collection, COLLECTION)
