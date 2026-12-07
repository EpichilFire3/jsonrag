"""Where the sweep's texts are embedded, and the text-embedding-3-large check (jsonrag_eval.sweep_embedding).

Spec items (final-comparison): Failure 39 (restricted data never reaches a free model, a Kaggle GPU or any endpoint the
data-class rule does not allow); Data flow, Retrieval sweep 3 (open data is embedded on a Kaggle GPU, restricted data,
FHIR included, on the local machine) and 7 (the embedder check repeats the sweep with text-embedding-3-large for each
format's chosen standard pipeline and the recipe pipeline, open data only); Behaviour 23 (the embedder check); the
technical constraint capping spend at USD 8.00, the embedder check included; and the ticket's criteria for restricted
data and the embedder check.

The Kaggle command line is the fake of tests/embedding/fake_kaggle_cli.py, which logs every invocation and keeps what a
push sent, so nothing reaches Kaggle. The filler's LocalEmbedder is the shared bge-small fixture; it embeds nothing here,
since a restricted upload is refused before anything is staged and an open upload only stages its texts. The spend
projection makes no request. No test reads a key, spends, or reaches the network: the sweeper and filler tests run
behind the shared network guard.
"""

import sys
from pathlib import Path

import pytest
from sweep_fixtures import (
    CERTS,
    FIRST_PIPELINE,
    NARROW,
    PATIENT,
    PATIENT_GOLD,
    PATIENT_MARKER,
    SECOND_PIPELINE,
    THIRD_PIPELINE,
    build_sweeper,
    key,
    question,
    read_rung,
    scored_row,
)

from jsonrag.embedding_cache import FileEmbeddingCache, embed_cached, make_cache_key
from jsonrag_eval.question_gold import AbsenceGold, BenchmarkGold
from jsonrag_eval.routing import RoutingError
from jsonrag_eval.sweep_choice import Choice, Choices, Setting
from jsonrag_eval.sweep_embedding import (
    check_selection,
    compare,
    data_class_of,
    embed_restricted,
    kaggle_filler,
    project_spend,
    texts_by_class,
)

FAKE_KAGGLE_CLI = Path(__file__).parents[1] / "embedding" / "fake_kaggle_cli.py"
FILL_NAME = "toy-researcher/jsonrag-sweep-fill"
RESTRICTED_TEXTS = ["Patient Zyxquorvale, born 1970", "Refund a captured payment"]
OPEN_TEXTS = ["list all pets", "rotate signing certificates"]


@pytest.mark.parametrize(
    ("document", "data_class"),
    [
        pytest.param(PATIENT, "restricted", id="fhir-bundle"),
        pytest.param("w-rest/payments.json", "restricted", id="restricted-openapi-workload"),
        pytest.param("w-pm/collection.json", "restricted", id="restricted-postman-workload"),
        pytest.param(CERTS, "open", id="open-openapi-workload"),
        pytest.param("crd/widgets.json", "open", id="crd"),
        pytest.param("geojson/harbour.json", "open", id="unseen-geojson"),
    ],
)
def test_document_data_class_follows_its_source(document, data_class):
    assert data_class_of(document) == data_class


def test_restricted_document_texts_are_listed_only_under_the_restricted_class(
    tmp_path, hash_embedder, no_hosted_endpoint
):
    sweeper = build_sweeper(tmp_path, hash_embedder)
    questions = [
        question("q-cert"),
        question("q-patient", fmt="fhir", kind="deep_fact", document=PATIENT, gold=PATIENT_GOLD),
    ]
    grouped = texts_by_class(sweeper, questions, NARROW)
    holding_the_patient = {
        data_class: any(PATIENT_MARKER in text for text in texts) for data_class, texts in grouped.items()
    }
    assert holding_the_patient == {"restricted": True, "open": False}


def test_restricted_texts_are_embedded_into_the_cache_by_the_embedder_given(tmp_path, hash_embedder):
    cache = FileEmbeddingCache(tmp_path / "cache")
    embed_restricted(hash_embedder, cache, RESTRICTED_TEXTS)
    keys = [make_cache_key(hash_embedder, "document", text) for text in RESTRICTED_TEXTS]
    assert [vector is None for vector in FileEmbeddingCache(tmp_path / "cache").get(keys)] == [False, False]


def test_restricted_embedding_returns_how_many_texts_were_given(tmp_path, hash_embedder):
    assert embed_restricted(hash_embedder, FileEmbeddingCache(tmp_path / "cache"), RESTRICTED_TEXTS) == 2


@pytest.fixture
def kaggle(monkeypatch, tmp_path):
    """The fake Kaggle side, with nothing received: a stub token and an empty Kaggle configuration directory, so nothing
    the filler starts can find real Kaggle credentials."""
    config = tmp_path / "kaggle-config"
    config.mkdir()
    monkeypatch.setenv("KAGGLE_API_TOKEN", "kaggle-token-stub")
    monkeypatch.setenv("KAGGLE_CONFIG_DIR", str(config))
    root = tmp_path / "kaggle"
    root.mkdir()
    (root / "invocations.jsonl").touch()
    return root


def fake_cli(root):
    return (sys.executable, str(FAKE_KAGGLE_CLI), str(root))


def test_restricted_kaggle_fill_is_refused_before_anything_reaches_kaggle(
    bge_small, kaggle, tmp_path, no_hosted_endpoint
):
    filler = kaggle_filler(bge_small, "restricted", FILL_NAME, tmp_path / "fill", cli=fake_cli(kaggle))
    with pytest.raises(RoutingError):
        filler.upload(RESTRICTED_TEXTS, "document")
    assert (kaggle / "invocations.jsonl").read_text(encoding="utf-8") == ""


def test_open_kaggle_fill_sends_its_texts_to_kaggle(bge_small, kaggle, tmp_path, no_hosted_endpoint):
    filler = kaggle_filler(bge_small, "open", FILL_NAME, tmp_path / "fill", cli=fake_cli(kaggle))
    filler.upload(OPEN_TEXTS, "document")
    received = (kaggle / "received" / "dataset" / "texts.jsonl").read_text(encoding="utf-8")
    assert sorted(line for line in received.split("\n") if line) == ['"list all pets"', '"rotate signing certificates"']


SPEND_TEXTS = ["list all pets"]


def test_spend_projection_counts_no_tokens_for_texts_the_cache_holds(tmp_path, hash_embedder):
    cache = FileEmbeddingCache(tmp_path / "cache")
    embed_cached(hash_embedder, cache, SPEND_TEXTS, "document")
    held = cache.get([make_cache_key(hash_embedder, "document", text) for text in SPEND_TEXTS])
    assert [vector is None for vector in held] == [False]
    assert project_spend(hash_embedder, cache, SPEND_TEXTS, 0.0).tokens == 0


def test_spend_projection_at_the_cap_is_not_within_it(tmp_path, hash_embedder):
    cache = FileEmbeddingCache(tmp_path / "cache")
    assert cache.get([make_cache_key(hash_embedder, "document", text) for text in SPEND_TEXTS]) == [None]
    assert project_spend(hash_embedder, cache, SPEND_TEXTS, 8.00).is_within_cap is False


def test_spend_projection_just_under_the_cap_is_within_it(tmp_path, hash_embedder):
    cache = FileEmbeddingCache(tmp_path / "cache")
    assert cache.get([make_cache_key(hash_embedder, "document", text) for text in SPEND_TEXTS]) == [None]
    assert project_spend(hash_embedder, cache, SPEND_TEXTS, 7.99).is_within_cap is True


def choice(fmt, pipeline, k):
    return Choice(format=fmt, setting=Setting(pipeline=pipeline, k=k), basis="tuned", every_field=0.5, wins=None)


CHOICES = Choices(
    choices=(
        choice("crd", FIRST_PIPELINE, 10),
        choice("geojson", SECOND_PIPELINE, 5),
        choice("fhir", THIRD_PIPELINE, 20),
    )
)


def test_embedder_check_runs_the_chosen_standard_pipeline_of_each_format_given():
    selection = check_selection(CHOICES, ["crd", "geojson"])
    assert {key(pipeline) for pipeline in selection.standard} == {key(FIRST_PIPELINE), key(SECOND_PIPELINE)}


def test_embedder_check_runs_the_recipe_pipeline_and_not_full_jsonrag():
    selection = check_selection(CHOICES, ["crd", "geojson"])
    assert (selection.has_recipe, selection.has_jsonrag) == (True, False)


@pytest.fixture(scope="module")
def standard(tmp_path_factory, make_hash_embedder, refuse_connections):
    """The rung value of a standard pipeline row, from a narrow sweep behind the network guard."""
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        return read_rung(tmp_path_factory.mktemp("rung"), make_hash_embedder(), NARROW)


def test_comparison_lays_large_figures_beside_bge_figures_for_a_setting_both_scored(standard):
    bge = [
        scored_row(standard, "crd-q0", "crd", FIRST_PIPELINE, True, fraction=1.0, split="held_out"),
        scored_row(standard, "crd-q1", "crd", FIRST_PIPELINE, False, fraction=0.25, split="held_out"),
    ]
    large = [
        scored_row(standard, "crd-q0", "crd", FIRST_PIPELINE, True, fraction=1.0, split="held_out"),
        scored_row(standard, "crd-q1", "crd", FIRST_PIPELINE, True, fraction=1.0, split="held_out"),
    ]
    figures = [
        (row.format, row.every_field_bge, row.every_field_large, row.fraction_bge, row.fraction_large)
        for row in compare(bge, large)
    ]
    assert figures == [("crd", pytest.approx(0.5), pytest.approx(1.0), pytest.approx(0.625), pytest.approx(1.0))]


def test_comparison_leaves_out_a_setting_only_one_embedder_scored(standard):
    bge = [
        scored_row(standard, "crd-q0", "crd", FIRST_PIPELINE, True, fraction=1.0, split="held_out"),
        scored_row(standard, "crd-q0", "crd", FIRST_PIPELINE, False, fraction=0.0, budget=2000, split="held_out"),
    ]
    large = [scored_row(standard, "crd-q0", "crd", FIRST_PIPELINE, True, fraction=1.0, split="held_out")]
    assert [row.budget for row in compare(bge, large)] == [8000]


@pytest.mark.parametrize(
    "gold",
    [
        pytest.param(BenchmarkGold(answer="72"), id="benchmark-answer"),
        pytest.param(AbsenceGold(key="deceasedDateTime", state="absent"), id="absent-key"),
    ],
)
def test_question_whose_gold_has_no_retrieval_part_lists_no_texts_to_embed(tmp_path, hash_embedder, gold):
    sweeper = build_sweeper(tmp_path, hash_embedder)
    # The same patient with retrieval gold does list texts, so an empty list is the gold's doing, not the document's.
    assert texts_by_class(sweeper, [question("q-fields", fmt="fhir", document=PATIENT, gold=PATIENT_GOLD)], NARROW)[
        "restricted"
    ]
    asked = question("q-answer-only", fmt="fhir", kind="absent_null", document=PATIENT, gold=gold)
    assert texts_by_class(sweeper, [asked], NARROW) == {"open": [], "restricted": []}
