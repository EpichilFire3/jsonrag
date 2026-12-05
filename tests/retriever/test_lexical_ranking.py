"""The lexical ranking: a retriever of any class built with `ranking="lexical"` orders primary units by the bm25-ident
order alone, loads no embedding model and embeds no text, at build or at query time, and a saved lexical build loads
without one. No class defaults to it: the default stays hybrid.

That no model is loaded is read from the default embedder's loader, jsonrag.retriever.load_default_embedder, the seam
tests/conftest.py already stands in for: here each load is kept in a list. That nothing is embedded is read from a
recording embedder given to the build, the external boundary.

ORCHARD has five operations whose bm25-ident order is known by hand. Every summary has six words and every path one, and
the three query words are each in one operation's summary, so term frequency alone orders bm25-ident: oak (rebate, 4
times), pine (tariff, 3 times), ash (invoice, twice). Yew and elm hold none of them. The document order (yew first), the
dense order of the embedder given (ash first) and the hybrid fusion of the two (ash first) all differ from it.
"""

import inspect
import json

import pytest
from matching_fixtures import OrderEmbedder, RecordingEmbedder, fill
from saved_build_fixtures import PETS_TEXT, QUERY

from jsonrag import retriever as product_retriever
from jsonrag.known_retrievers import CycloneDX15Retriever, KubernetesCRDV1Retriever
from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from jsonrag.retriever import Retriever

ORCHARD_QUERY = "invoice tariff rebate"
ORCHARD_SUMMARIES = {
    "/yew": "jasper krill lilac marble nectar opal",
    "/ash": "invoice invoice flint garnet heron indigo",
    "/elm": "pearl quartz ruby slate topaz umber",
    "/pine": "tariff tariff tariff copper dune ember",
    "/oak": "rebate rebate rebate rebate amber basalt",
}
ORCHARD = {
    "openapi": "3.0.3",
    "info": {"title": "Orchard", "version": "1.0.0"},
    "paths": {
        path: {"get": {"summary": summary, "responses": {"200": {"description": "Done"}}}}
        for path, summary in ORCHARD_SUMMARIES.items()
    },
}
# Dense alone puts ash first; hybrid fusion of this order with bm25-ident puts ash first too.
DENSE_ORDER = ("/ash", "/yew", "/elm", "/pine", "/oak")
NO_PRIMARY_UNITS = {"openapi": "3.0.3", "info": {"title": "Empty Desk", "version": "1.0.0"}, "paths": {}}

# 86 operations of three view texts each: 258 texts, more than a build embeds without its slow-embed warning.
SHELVES = json.dumps(
    fill({"openapi": "3.0.3", "info": {"title": "Shelves", "version": "1.0.0"}, "paths": {}}, operations=86)
)

CLASSES = [
    pytest.param("2.0", Swagger20Retriever, id="swagger-2.0"),
    pytest.param("3.0", OpenAPI30Retriever, id="openapi-3.0"),
    pytest.param("3.1", OpenAPI31Retriever, id="openapi-3.1"),
]


@pytest.fixture
def default_loads(hash_embedder, monkeypatch):
    """Every load of the default embedder, kept in the list returned. A load gets the hash embedder."""
    loads = []

    def load(*arguments, **options):
        loads.append((arguments, options))
        return hash_embedder

    monkeypatch.setattr(product_retriever, "load_default_embedder", load)
    return loads


def test_lexical_build_loads_no_embedding_model(default_loads, tmp_path):
    OpenAPI30Retriever(SHELVES, cache_directory=tmp_path, ranking="lexical")
    assert default_loads == []


def test_lexical_retrieve_loads_no_embedding_model(default_loads, tmp_path):
    retriever = OpenAPI30Retriever(SHELVES, cache_directory=tmp_path, ranking="lexical")
    retriever.retrieve("read shelf")
    assert default_loads == []


@pytest.mark.parametrize(("version", "cls"), CLASSES)
def test_lexical_build_embeds_no_text_through_an_embedder_given(change_document, hash_embedder, tmp_path, version, cls):
    embedder = RecordingEmbedder(hash_embedder)
    cls(json.dumps(change_document(version, {})), embedder=embedder, cache_directory=tmp_path, ranking="lexical")
    assert embedder.calls == []


def test_lexical_retrieve_embeds_no_query_through_an_embedder_given(hash_embedder, tmp_path):
    embedder = RecordingEmbedder(hash_embedder)
    retriever = OpenAPI30Retriever(SHELVES, embedder=embedder, cache_directory=tmp_path, ranking="lexical")
    retriever.retrieve("read shelf")
    assert embedder.calls == []


def test_lexical_ranking_orders_results_by_bm25_ident_alone(tmp_path):
    retriever = OpenAPI30Retriever(
        json.dumps(ORCHARD), embedder=OrderEmbedder(DENSE_ORDER), cache_directory=tmp_path, ranking="lexical"
    )
    names = [result.display_name for result in retriever.retrieve(ORCHARD_QUERY).results]
    assert names[:3] == ["GET /oak", "GET /pine", "GET /ash"]


@pytest.mark.parametrize(
    ("document", "query"),
    [
        pytest.param(ORCHARD, "zebra quagga okapi", id="query-of-no-word-in-the-views"),
        pytest.param(NO_PRIMARY_UNITS, "rebate", id="document-without-primary-units"),
    ],
)
def test_lexical_query_matching_no_word_returns_no_ranked_results(tmp_path, document, query):
    retriever = OpenAPI30Retriever(json.dumps(document), cache_directory=tmp_path, ranking="lexical")
    assert list(retriever.retrieve(query).results) == []


@pytest.fixture
def saved_lexical(tmp_path):
    """PETS built with the lexical ranking and saved, and the build."""
    built = OpenAPI30Retriever(PETS_TEXT, cache_directory=tmp_path / "vectors", ranking="lexical")
    path = tmp_path / "pets.saved"
    built.save(path)
    return built, path


def test_saved_lexical_build_loads_without_an_embedding_model(saved_lexical, default_loads, tmp_path):
    _built, path = saved_lexical
    OpenAPI30Retriever.load(path, cache_directory=tmp_path / "loaded-vectors", ranking="lexical")
    assert default_loads == []


def test_saved_lexical_build_answers_as_the_build_did(saved_lexical, tmp_path):
    built, path = saved_lexical
    loaded = OpenAPI30Retriever.load(path, cache_directory=tmp_path / "loaded-vectors", ranking="lexical")
    assert loaded.retrieve(QUERY) == built.retrieve(QUERY)


@pytest.mark.parametrize(("version", "cls"), CLASSES)
def test_class_built_without_a_ranking_embeds_the_query(change_document, hash_embedder, tmp_path, version, cls):
    embedder = RecordingEmbedder(hash_embedder)
    retriever = cls(json.dumps(change_document(version, {})), embedder=embedder, cache_directory=tmp_path)
    retriever.retrieve("every pet")
    assert embedder.list_texts("query") == ["every pet"]


@pytest.mark.parametrize(
    "cls",
    [
        pytest.param(Retriever, id="Retriever"),
        pytest.param(CycloneDX15Retriever, id="CycloneDX15Retriever"),
        pytest.param(KubernetesCRDV1Retriever, id="KubernetesCRDV1Retriever"),
    ],
)
def test_constructor_default_ranking_is_hybrid(cls):
    assert inspect.signature(cls).parameters["ranking"].default == "hybrid"
