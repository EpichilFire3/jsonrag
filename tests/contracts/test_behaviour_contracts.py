"""The behaviour contracts: typing.Protocol classes in two tiers, the retriever's inputs, the
family-agnostic partition strategy, hits a baseline chunker emits directly, and the embedder's
default asynchronous embed (.spec/p1-harness-core.md, requirements 12, 13 and 14)."""

import asyncio
import inspect
import json
import threading
import typing
from collections.abc import Sequence

import numpy as np
import pytest

from jsonrag.contracts import Hit, Segment, UnitGraph
from jsonrag.protocols import VERSIONS, Adapter, Embedder, EmbeddingCache
from jsonrag.provisional import Filter, PartitionStrategy, Retriever, TextBuilder

BEHAVIOUR_CONTRACTS = [
    pytest.param(Adapter, id="Adapter"),
    pytest.param(Embedder, id="Embedder"),
    pytest.param(EmbeddingCache, id="EmbeddingCache"),
    pytest.param(PartitionStrategy, id="PartitionStrategy"),
    pytest.param(TextBuilder, id="TextBuilder"),
    pytest.param(Retriever, id="Retriever"),
    pytest.param(Filter, id="Filter"),
]


class _SyncOnlyEmbedder(Embedder):
    """An implementation that provides only the synchronous embed, so aembed is the contract's
    default. It records the thread each embed call runs on."""

    def __init__(self) -> None:
        self.embed_threads: list[int] = []

    @property
    def model(self) -> str:
        return "toy/sync-only"

    @property
    def revision(self) -> str:
        return "0000000000000000000000000000000000000001"

    @property
    def input_limit(self) -> int:
        return 512

    def count_tokens(self, texts, mode):
        return [len(text.split()) + 2 for text in texts]

    def embed(self, texts, mode):
        self.embed_threads.append(threading.get_ident())
        return np.array([[float(len(text)), 1.0] for text in texts], dtype=np.float32)


@pytest.mark.parametrize("contract", BEHAVIOUR_CONTRACTS)
def test_behaviour_contract_is_a_typing_protocol(contract):
    assert typing.Protocol in contract.__mro__


@pytest.mark.parametrize(
    ("contract", "tier"),
    [
        pytest.param(Adapter, "jsonrag.protocols", id="Adapter-frozen"),
        pytest.param(Embedder, "jsonrag.protocols", id="Embedder-frozen"),
        pytest.param(EmbeddingCache, "jsonrag.protocols", id="EmbeddingCache-frozen"),
        pytest.param(PartitionStrategy, "jsonrag.provisional", id="PartitionStrategy-provisional"),
        pytest.param(TextBuilder, "jsonrag.provisional", id="TextBuilder-provisional"),
        pytest.param(Retriever, "jsonrag.provisional", id="Retriever-provisional"),
        pytest.param(Filter, "jsonrag.provisional", id="Filter-provisional"),
    ],
)
def test_behaviour_contract_sits_in_its_tier(contract, tier):
    assert contract.__module__ == tier


@pytest.mark.parametrize(
    "contract",
    [
        pytest.param(Adapter, id="Adapter"),
        pytest.param(Embedder, id="Embedder"),
        pytest.param(EmbeddingCache, id="EmbeddingCache"),
    ],
)
def test_frozen_tier_contract_is_frozen_at_version_1_0(contract):
    assert VERSIONS[contract] == "1.0.0"


def test_only_the_three_frozen_protocols_carry_a_version():
    assert set(VERSIONS) == {Adapter, Embedder, EmbeddingCache}


def test_retriever_inputs_include_the_explicit_filters_extracted_filters_and_candidate_set():
    inputs = set(inspect.signature(Retriever.retrieve).parameters)
    assert {"explicit", "extracted", "candidates"} <= inputs


def test_partition_strategy_is_a_function_from_a_unit_graph_to_segments():
    assert typing.get_type_hints(PartitionStrategy.partition) == {
        "graph": UnitGraph,
        "return": Sequence[Segment],
    }


def test_hit_is_built_from_a_document_pointers_and_text_alone(read_version):
    hit = Hit(
        document="file:///corpus/openapi/petstore.json",
        pointers=("/paths/~1pets/get",),
        text="GET /pets\nList all pets",
    )
    assert json.loads(hit.model_dump_json()) == {
        "schema_version": read_version(Hit),
        "document": "file:///corpus/openapi/petstore.json",
        "pointers": ["/paths/~1pets/get"],
        "text": "GET /pets\nList all pets",
    }


def test_default_async_embed_returns_the_synchronous_embed_vectors():
    vectors = asyncio.run(_SyncOnlyEmbedder().aembed(["get pets", "cancel"], "document"))
    assert vectors.tolist() == [[8.0, 1.0], [6.0, 1.0]]


def test_default_async_embed_runs_the_synchronous_embed_in_another_thread():
    embedder = _SyncOnlyEmbedder()

    async def embed_from_the_event_loop() -> int:
        await embedder.aembed(["list all pets"], "query")
        return threading.get_ident()

    loop_thread = asyncio.run(embed_from_the_event_loop())
    assert [thread == loop_thread for thread in embedder.embed_threads] == [False]
