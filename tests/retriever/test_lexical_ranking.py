"""The lexical ranking: a retriever of any class built with `ranking="lexical"` orders primary units by the bm25-ident
order alone, loads no embedding model and embeds no text, at build or at query time, and a saved lexical build loads
without one. No class defaults to it: the default stays hybrid.

An embedder given together with the lexical ranking is refused, by the constructor and by load, naming both, before
anything is built or read. A saved lexical build loaded with another ranking is refused, naming ranking="lexical",
before any model is loaded; a saved build with vectors loaded with the lexical ranking ranks lexically and leaves them
unused.

That no model is loaded is read from the default embedder's loader, jsonrag.retriever.load_default_embedder, the seam
tests/conftest.py already stands in for: its default_loads keeps each load in a list. A lexical retriever is given no
embedder, so with no load there is nothing to embed with; that no vector is written is read from the vector cache
directory the build is given. The measured find tool, find_operations, answers under the lexical ranking as retrieve
does: a query that matches no word of any view text finds nothing.

ORCHARD has five operations whose bm25-ident order is known by hand. Every summary has six words and every path one, and
the three query words are each in one operation's summary, so term frequency alone orders bm25-ident: oak (rebate, 4
times), pine (tariff, 3 times), ash (invoice, twice). Yew and elm hold none of them. The document order (yew first), the
dense order of the order embedder (ash first) and the hybrid fusion of the two (ash first) all differ from it.
"""

import inspect
import json

import pytest
from matching_fixtures import LEXICAL, OrderEmbedder, RecordingEmbedder, fill
from saved_build_fixtures import PETS_TEXT, QUERY

from jsonrag.known_retrievers import CycloneDX15Retriever, KubernetesCRDV1Retriever
from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever, Swagger20Retriever
from jsonrag.retriever import Retriever
from jsonrag.saved_build import SavedBuildRefused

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


def test_lexical_build_loads_no_embedding_model(default_loads, tmp_path):
    OpenAPI30Retriever(SHELVES, cache_directory=tmp_path, ranking="lexical")
    assert default_loads == []


def test_lexical_retrieve_loads_no_embedding_model(default_loads, tmp_path):
    retriever = OpenAPI30Retriever(SHELVES, cache_directory=tmp_path, ranking="lexical")
    retriever.retrieve("read shelf")
    assert default_loads == []


@pytest.mark.parametrize(("version", "cls"), CLASSES)
def test_lexical_build_of_any_class_loads_no_model_and_writes_no_vector(
    change_document, default_loads, tmp_path, version, cls
):
    cls(json.dumps(change_document(version, {})), cache_directory=tmp_path, ranking="lexical")
    vectors = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert (default_loads, vectors) == ([], [])


def rank_orchard(directory, **options):
    """The display names of the first three results ORCHARD built with the options gives for ORCHARD_QUERY, in a ranked
    list of at most ten with no whole document and no rest unit (spec Behaviours 2, 3 and 4)."""
    retriever = OpenAPI30Retriever(
        json.dumps(ORCHARD),
        cache_directory=directory,
        whole_document=False,
        rest_unit=False,
        result_cap=10,
        **options,
    )
    return [result.display_name for result in retriever.retrieve(ORCHARD_QUERY).results][:3]


def test_lexical_ranking_orders_results_by_bm25_ident_alone(tmp_path):
    lexical = rank_orchard(tmp_path, ranking="lexical")
    others = [rank_orchard(tmp_path, embedder=OrderEmbedder(DENSE_ORDER), ranking=name) for name in ("hybrid", "dense")]
    assert lexical == ["GET /oak", "GET /pine", "GET /ash"]
    assert lexical not in others, others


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


def find_under_lexical(directory, query):
    """The ORCHARD paths the find tool of a lexical retriever lists for the query, in ORCHARD's order, and its error
    flag."""
    retriever = OpenAPI30Retriever(json.dumps(ORCHARD), cache_directory=directory, ranking="lexical")
    text, is_error = retriever.call_tool("find_operations", {"query": query})
    return [path for path in ORCHARD_SUMMARIES if path in text], is_error


def test_lexical_find_tool_with_a_query_matching_no_word_finds_no_operation(tmp_path):
    assert find_under_lexical(tmp_path, "zebra quagga okapi") == ([], False)


def test_lexical_find_tool_with_a_query_word_lists_the_operation_holding_it(tmp_path):
    found, is_error = find_under_lexical(tmp_path, "rebate")
    assert ("/oak" in found, is_error) == (True, False), found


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


def test_plain_load_of_a_saved_lexical_build_ranks_lexically_without_a_model(saved_lexical, default_loads, tmp_path):
    built, path = saved_lexical
    loaded = OpenAPI30Retriever.load(path, cache_directory=tmp_path / "loaded-vectors")
    assert (loaded.retrieve(QUERY) == built.retrieve(QUERY), default_loads) == (True, [])


def test_saved_lexical_build_loaded_with_another_ranking_is_refused_naming_it_before_any_model_loads(
    saved_lexical, default_loads, tmp_path
):
    _built, path = saved_lexical
    with pytest.raises(SavedBuildRefused) as refusal:
        OpenAPI30Retriever.load(path, cache_directory=tmp_path / "loaded-vectors", ranking="dense")
    message = str(refusal.value)
    assert (LEXICAL.search(message) is not None, default_loads) == (True, []), message


def ranked(context):
    """The pointers and the score of each result of a Context, in rank order."""
    return [(result.pointers, result.score) for result in context.results]


@pytest.mark.parametrize("ranking", ["hybrid", "dense"])
def test_saved_build_with_vectors_loaded_with_ranking_lexical_ranks_as_a_lexical_build_without_a_model(
    hash_embedder, default_loads, tmp_path, ranking
):
    saved = OpenAPI30Retriever(PETS_TEXT, embedder=hash_embedder, cache_directory=tmp_path / "vectors", ranking=ranking)
    path = tmp_path / "pets.saved"
    saved.save(path)
    lexical = OpenAPI30Retriever(PETS_TEXT, cache_directory=tmp_path / "lexical-vectors", ranking="lexical")
    loaded = OpenAPI30Retriever.load(path, cache_directory=tmp_path / "loaded-vectors", ranking="lexical")
    assert (ranked(loaded.retrieve(QUERY)), default_loads) == (ranked(lexical.retrieve(QUERY)), [])


def construct_with(directory, embedder):
    # Text that does not parse: a constructor that read it before checking its arguments raises LoadError.
    OpenAPI30Retriever("{", embedder=embedder, cache_directory=directory, ranking="lexical")


def load_with(directory, embedder):
    # A path that names no file: a load that read it before checking its arguments raises another error.
    OpenAPI30Retriever.load(directory / "absent.saved", embedder=embedder, cache_directory=directory, ranking="lexical")


# A message that names the embedder (any case) and ranking="lexical", in either order.
EMBEDDER_AND_LEXICAL = rf"(?is)^(?=.*embedder).*{LEXICAL.pattern}"


@pytest.mark.parametrize("start", [pytest.param(construct_with, id="constructor"), pytest.param(load_with, id="load")])
def test_embedder_given_with_ranking_lexical_is_refused_naming_both_before_anything_is_read(
    hash_embedder, tmp_path, start
):
    embedder = RecordingEmbedder(hash_embedder)
    with pytest.raises(ValueError, match=EMBEDDER_AND_LEXICAL) as refusal:
        start(tmp_path, embedder)
    message = str(refusal.value)
    named = ("embedder" in message.lower(), LEXICAL.search(message) is not None)
    assert (isinstance(refusal.value, SavedBuildRefused), named, embedder.calls) == (False, (True, True), []), message


@pytest.mark.parametrize(("version", "cls"), CLASSES)
def test_class_built_without_a_ranking_embeds_the_query(change_document, hash_embedder, tmp_path, version, cls):
    embedder = RecordingEmbedder(hash_embedder)
    # With the whole document off the query is ranked (spec Behaviour 3); otherwise a small document comes back whole.
    retriever = cls(
        json.dumps(change_document(version, {})),
        embedder=embedder,
        cache_directory=tmp_path,
        whole_document=False,
        rest_unit=False,
        result_cap=10,
    )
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
