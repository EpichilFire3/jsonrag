"""The embedder and the vector cache of a build, and what a second retrieve costs. The tests look at what is embedded
and rendered instead of timing it.

What a build embeds is read from a recording embedder, the external boundary. That a repeated retrieve renders nothing new
is read from its results: a result rendered again would hold another value object.

The last two tests, of the default embedder's identity and of the scores it gives, load bge-base. They are marked
`realdata` and run only with --realdata.
"""

import copy
import json

import numpy as np
import pytest
from matching_fixtures import (
    GROUNDS,
    WITHIN_THE_CAP,
    OrderEmbedder,
    RecordingEmbedder,
    fill,
    read,
    write_original_views,
)

from jsonrag.local_embedder import LocalEmbedder, default_embedder
from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.protocols import Embedder

BGE_BASE = "BAAI/bge-base-en-v1.5"
BGE_BASE_REVISION = "a5beb1e3e68b9ab74eb54cfd186867f64f240e1a"
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "

PETS = {
    "openapi": "3.0.3",
    "info": {"title": "Pets", "version": "1.0.0"},
    "paths": {"/pets": read("listPets", "List every pet"), "/owners": read("listOwners", "List every owner")},
}


def test_build_over_a_warm_cache_makes_no_embedder_call(hash_embedder, tmp_path):
    OpenAPI30Retriever(json.dumps(PETS), embedder=hash_embedder, cache_directory=tmp_path)
    second = RecordingEmbedder(hash_embedder)
    OpenAPI30Retriever(json.dumps(PETS), embedder=second, cache_directory=tmp_path)
    assert second.calls == []


def test_build_embeds_only_the_texts_the_cache_lacks(hash_embedder, tmp_path, build_original_graph):
    OpenAPI30Retriever(json.dumps(PETS), embedder=hash_embedder, cache_directory=tmp_path)
    grown = copy.deepcopy(PETS)
    grown["paths"]["/vets"] = read("listVets", "List every vet")
    second = RecordingEmbedder(hash_embedder)
    OpenAPI30Retriever(json.dumps(grown), embedder=second, cache_directory=tmp_path)
    added = write_original_views(build_original_graph(grown))["/paths/~1vets/get"]
    assert sorted(second.list_texts("document")) == sorted(added)


def test_query_is_embedded_in_query_mode_without_its_instruction(hash_embedder, tmp_path):
    embedder = RecordingEmbedder(hash_embedder)
    OpenAPI30Retriever(
        json.dumps(PETS),
        embedder=embedder,
        cache_directory=tmp_path,
        whole_document=False,
        rest_unit=False,
        result_cap=10,
    ).retrieve("find my pet")
    assert embedder.list_texts("query") == ["find my pet"]


class EmbedOnly(Embedder):
    """A subclass that declares no model and revision and counts no tokens."""

    def __init__(self):
        self.embedded = []

    def embed(self, texts, mode):
        self.embedded.extend(texts)
        return np.array([[1.0, len(text)] for text in texts], dtype=np.float32)


def test_embedder_without_a_model_and_revision_is_not_cached(tmp_path):
    first, second = EmbedOnly(), EmbedOnly()
    OpenAPI30Retriever(json.dumps(PETS), embedder=first, cache_directory=tmp_path)
    OpenAPI30Retriever(json.dumps(PETS), embedder=second, cache_directory=tmp_path)
    # Three view texts for each of two operations plus the one rest-of-document text, both times.
    assert (len(second.embedded), sorted(second.embedded)) == (7, sorted(first.embedded))


class EmbedderDown(Exception):
    """What the failing embedder raises."""


class FailingEmbedder(OrderEmbedder):
    def embed(self, texts, mode):
        raise EmbedderDown("the model file is gone")


def test_error_of_the_embedder_during_the_build_reaches_the_caller(tmp_path):
    with pytest.raises(EmbedderDown, match="the model file is gone"):
        OpenAPI30Retriever(json.dumps(PETS), embedder=FailingEmbedder(["/pets"]), cache_directory=tmp_path)


# Under equal-split the renders depend on the share, so they are made by the first retrieve, not by the build.
@pytest.mark.parametrize("operations", [pytest.param(12, id="rank-greedy"), pytest.param(101, id="equal-split")])
def test_repeated_retrieve_renders_nothing_new(operations):
    retriever = OpenAPI30Retriever(json.dumps(fill(GROUNDS, operations)), embedder=OrderEmbedder(WITHIN_THE_CAP))
    first = retriever.retrieve("list kennels")
    second = retriever.retrieve("list kennels")
    rendered = [(a.value, b.value) for a, b in zip(first.results, second.results, strict=True) if not a.is_stub]
    assert (second.text, len(rendered) > 1, [a is b for a, b in rendered]) == (first.text, True, [True] * len(rendered))


def test_retriever_without_an_embedder_ranks_with_the_default_one(hash_embedder, tmp_path, monkeypatch):
    default = RecordingEmbedder(hash_embedder)
    monkeypatch.setattr("jsonrag.retriever.load_default_embedder", lambda: default)
    OpenAPI30Retriever(
        json.dumps(PETS), cache_directory=tmp_path, whole_document=False, rest_unit=False, result_cap=10
    ).retrieve("find my pet")
    assert (len(default.list_texts("document")), default.list_texts("query")) == (6, ["find my pet"])


@pytest.mark.realdata
def test_default_embedder_is_bge_base_at_its_pinned_revision():
    embedder = default_embedder()
    assert (embedder.model, embedder.revision) == (BGE_BASE, BGE_BASE_REVISION)


@pytest.mark.realdata
def test_retriever_without_an_embedder_scores_with_bge_base_and_its_query_instruction(tmp_path, build_original_graph):
    # The scores of ranked operations: by default so small a document is given whole, with no score.
    retriever = OpenAPI30Retriever(
        json.dumps(PETS), cache_directory=tmp_path, ranking="dense", whole_document=False, rest_unit=False
    )
    scores = {result.pointers[0]: result.score for result in retriever.retrieve("find my pet").results}
    pinned_prefixes = {"document": "", "query": QUERY_INSTRUCTION}
    bge_base = LocalEmbedder(BGE_BASE, BGE_BASE_REVISION, provider="cpu", prefixes=pinned_prefixes)
    [query] = bge_base.embed([f"{QUERY_INSTRUCTION}find my pet"], "document")
    views = write_original_views(build_original_graph(PETS))
    expected = {pointer: max(bge_base.embed(list(texts), "document") @ query) for pointer, texts in views.items()}
    assert scores == pytest.approx(expected, abs=1e-4)
