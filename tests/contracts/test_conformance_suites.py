"""The product ships a conformance suite per contract, runnable against any implementation,
including experiment variants: a deliberately broken toy implementation fails it and a correct
one passes (.spec/p1-harness-core.md, requirement 28; ticket criterion 10).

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
    check_filter,
    check_partition,
    check_retriever,
    check_text_builder,
)
from jsonrag.contracts import Segment, UnitGraph, UnitRecord
from jsonrag.protocols import Embedder
from jsonrag.provisional import Constraint, Entry, Ranked

SAMPLE_TEXTS = ["list all pets", "cancel an authorised payment", "health check"]

# Some entries hold a filterable value the others lack: only the first has a path, only the
# second an auth type.
SAMPLE_ENTRIES = [
    Entry(texts=("list all pets", "GET /pets"), filterable={"method": ("GET",), "path": ("/pets",)}),
    Entry(
        texts=("cancel an authorised payment", "POST {{baseUrl}}/cancels"),
        filterable={"method": ("POST",), "auth": ("bearer",)},
    ),
    Entry(texts=("health check", "GET {{baseUrl}}/health"), filterable={"method": ("GET",)}),
]
SAMPLE_QUERIES = ["GET the pets", "cancel a payment"]

HTTP_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE"})
_PREFIXES = {"document": "passage: ", "query": "query: "}


def holds_constraint(values, constraint) -> bool:
    """Exact: one of the values equals the constraint's value, type included. Prefix: one of them is
    a string that starts with the constraint's string value."""
    if constraint.match == "exact":
        return any((type(value), value) == (type(constraint.value), constraint.value) for value in values)
    return any(
        isinstance(value, str) and isinstance(constraint.value, str) and value.startswith(constraint.value)
        for value in values
    )


def meets_every_constraint(filterable, constraints) -> bool:
    return all(holds_constraint(filterable.get(constraint.key, ()), constraint) for constraint in constraints)


def score_entry(words: set, entry: Entry) -> float:
    """Jaccard word overlap between the query words and the entry's best text."""
    best = 0.0
    for text in entry.texts:
        text_words = set(text.lower().split())
        best = max(best, len(words & text_words) / max(len(words | text_words), 1))
    return best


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


class _OverlapRetriever:
    """Correct: ranks the candidates that meet every explicit and extracted constraint by word
    overlap, best first, only inside the candidate set."""

    def __init__(self) -> None:
        self._entries: list[Entry] = []

    def index(self, entries):
        self._entries = list(entries)

    def retrieve(self, query, k, *, candidates, explicit, extracted):
        words = set(query.lower().split())
        constraints = [*explicit, *extracted]
        admitted = [
            position
            for position in sorted(set(candidates))
            if meets_every_constraint(self._entries[position].filterable, constraints)
        ]
        ranked = [Ranked(position=position, score=score_entry(words, self._entries[position])) for position in admitted]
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


class _MethodFilter:
    """Correct: extracts an exact method constraint for each HTTP method the query names, and admits
    a candidate whose filterable values meet every constraint."""

    def extract(self, query):
        return [Constraint(key="method", value=word, match="exact") for word in query.split() if word in HTTP_METHODS]

    def admits(self, filterable, constraints):
        return meets_every_constraint(filterable, constraints)


class _AdmitAllFilter(_MethodFilter):
    """Broken: admits every candidate, so a non-empty constraint that should exclude one excludes
    nothing."""

    def admits(self, filterable, constraints):
        return True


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


class _WorkedMappingAdapter:
    """Correct: a Postman Collection v2.1 adapter that detects version 2.1.0 from info.schema and
    builds the unit graph hand-built from the spec's worked mapping, with the sha256 it is given."""

    def __init__(self, graph_payload: dict) -> None:
        self._graph_payload = graph_payload

    @property
    def family(self) -> str:
        return "postman"

    @property
    def filterable_keys(self) -> frozenset[str]:
        return frozenset({"method", "type", "mode", "path"})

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
        return UnitGraph.model_validate({**self._graph_payload, "sha256": sha256})


class _OutOfDocumentAdapter(_WorkedMappingAdapter):
    """Broken: its one unit points at /item/9, which the collection lacks."""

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


def test_filter_suite_passes_a_correct_filter():
    assert check_filter(_MethodFilter(), SAMPLE_QUERIES, SAMPLE_ENTRIES) is None


def test_filter_suite_fails_a_filter_that_admits_whatever_the_constraints_say():
    with pytest.raises(ConformanceError):
        check_filter(_AdmitAllFilter(), SAMPLE_QUERIES, SAMPLE_ENTRIES)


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


def test_text_builder_suite_passes_a_correct_builder(postman_graph_payload, postman_ids):
    graph = UnitGraph.model_validate(postman_graph_payload)
    segments = [
        Segment(units=(postman_ids.cancel_request,), leaf=None),
        Segment(units=(postman_ids.cancels_folder, postman_ids.cancel_request), leaf=None),
    ]
    assert check_text_builder(_DisplayNameTextBuilder(), graph, segments) is None


def test_text_builder_suite_fails_a_builder_that_composes_no_text(postman_graph_payload, postman_ids):
    graph = UnitGraph.model_validate(postman_graph_payload)
    segments = [Segment(units=(postman_ids.cancel_request,), leaf=None)]
    with pytest.raises(ConformanceError):
        check_text_builder(_SilentTextBuilder(), graph, segments)


def test_adapter_suite_passes_an_adapter_building_the_postman_worked_mapping(
    postman_collection, postman_graph_payload, postman_ids
):
    adapter = _WorkedMappingAdapter(postman_graph_payload)
    assert check_adapter(adapter, postman_collection, postman_ids.document) is None


def test_adapter_suite_fails_an_adapter_whose_units_point_outside_the_document(
    postman_collection, postman_graph_payload, postman_ids
):
    adapter = _OutOfDocumentAdapter(postman_graph_payload)
    with pytest.raises(ConformanceError):
        check_adapter(adapter, postman_collection, postman_ids.document)
