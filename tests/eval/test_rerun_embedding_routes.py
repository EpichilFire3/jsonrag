"""Where run 1 embeds a document's texts (jsonrag_eval.sweep_embedding.kaggle_route and odbl_filler).

Spec items (final-comparison-rerun): the technical constraint that FHIR's MIMIC-IV-on-FHIR demo data is open data (ODbL
v1.0) and any copy uploaded for embedding keeps the ODbL notice, while the other restricted workloads keep their data class;
Data flow, Tuning 2 (new pieces embedded with bge-base, open data on a Kaggle GPU); and the ticket's criterion that FHIR
may go to Kaggle with the ODbL notice while a document of any other restricted workload is still refused there. The
refusal of a restricted Kaggle fill itself is test_sweep_embedding_routes.py's
test_restricted_kaggle_fill_is_refused_before_anything_reaches_kaggle. The epic orchestrator's ruling (ledger "Round 3"):
tune takes the grid's candidate texts, embeds the new ones through a fill first, then scores on this machine with no CPU
embedding of the grid; so the fills need no finished tune, and what they embed covers every text the grid's sweep asks
for, as the sweep itself lists them (Sweeper.view_texts under the standard default, every standard pipeline and jsonrag).

The Kaggle command line is the fake of tests/embedding/fake_kaggle_cli.py, which keeps what a push sent, so nothing reaches
Kaggle. The filler's LocalEmbedder is the shared bge-small fixture; an upload only stages its texts.
"""

import json
import re
import sys
from pathlib import Path

import pytest
from sweep_fixtures import CERTS, PATIENT, PATIENT_GOLD, PATIENT_MARKER, build_sweeper, question

from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key
from jsonrag_eval.question_gold import FieldGold, Place
from jsonrag_eval.question_sets import QuestionRecords
from jsonrag_eval.rerun_run import Fill, fill, run_texts
from jsonrag_eval.rerun_sweep import STANDARD_DEFAULT
from jsonrag_eval.sweep import STANDARD_PIPELINES, Selection
from jsonrag_eval.sweep_embedding import ODBL, kaggle_route, odbl_filler

FAKE_KAGGLE_CLI = Path(__file__).parents[1] / "embedding" / "fake_kaggle_cli.py"
FILL_NAME = "toy-researcher/jsonrag-fhir-fill"
FHIR_TEXTS = ["Patient Zyxquorvale, born 1970"]


@pytest.mark.parametrize(
    ("document", "route"),
    [
        pytest.param(PATIENT, "odbl", id="fhir-bundle"),
        pytest.param("w-rest/payments.json", "restricted", id="restricted-openapi-workload"),
        pytest.param("w-pm/collection.json", "restricted", id="restricted-postman-workload"),
        pytest.param(CERTS, "open", id="open-openapi-workload"),
        pytest.param("crd/widgets.json", "open", id="crd"),
    ],
)
def test_document_kaggle_route_follows_its_source(document, route):
    assert kaggle_route(document) == route


@pytest.fixture
def kaggle(monkeypatch, tmp_path):
    """The fake Kaggle side, with nothing received: a stub token and an empty Kaggle configuration directory."""
    config = tmp_path / "kaggle-config"
    config.mkdir()
    monkeypatch.setenv("KAGGLE_API_TOKEN", "kaggle-token-stub")
    monkeypatch.setenv("KAGGLE_CONFIG_DIR", str(config))
    root = tmp_path / "kaggle"
    root.mkdir()
    (root / "invocations.jsonl").touch()
    return root


def upload_fhir(bge_small, kaggle, tmp_path):
    filler = odbl_filler(
        bge_small, FILL_NAME, tmp_path / "fill", cli=(sys.executable, str(FAKE_KAGGLE_CLI), str(kaggle))
    )
    filler.upload(FHIR_TEXTS, "document")
    return kaggle / "received" / "dataset"


def test_fhir_texts_reach_kaggle_through_the_odbl_fill(bge_small, kaggle, tmp_path, no_hosted_endpoint):
    received = upload_fhir(bge_small, kaggle, tmp_path)
    texts = (received / "texts.jsonl").read_text(encoding="utf-8")
    assert [line for line in texts.split("\n") if line] == ['"Patient Zyxquorvale, born 1970"']


def test_uploaded_fhir_copy_carries_the_odbl_notice(bge_small, kaggle, tmp_path, no_hosted_endpoint):
    received = upload_fhir(bge_small, kaggle, tmp_path)
    files = [path for path in received.rglob("*") if path.is_file()]
    assert "odbl" in "\n".join(path.read_text(encoding="utf-8") for path in files).lower()


# Ticket #192 criterion 4: the ODbL notice "names the MIMIC-IV Clinical Database Demo on FHIR version as PhysioNet lists
# it". The name is the criterion's. The version, 2.1.0, is the one the repository's transfer-results NOTICE records for
# the MIMIC-IV-on-FHIR demo (tests/docs/test_repository_licences.py). The version must sit within 60 characters of the
# name, so that the notice's own licence version (ODbL v1.0) cannot stand for it.
DATASET = re.escape("MIMIC-IV Clinical Database Demo on FHIR")
VERSION = re.escape("2.1.0")
NAMED_WITH_ITS_VERSION = re.compile(rf"{DATASET}.{{0,60}}{VERSION}|{VERSION}.{{0,60}}{DATASET}", re.IGNORECASE)


def test_odbl_notice_names_the_fhir_demo_dataset_at_its_physionet_version():
    # White space runs are made one space, so a line break inside the name does not hide it.
    assert NAMED_WITH_ITS_VERSION.search(re.sub(r"\s+", " ", str(ODBL))) is not None, ODBL


def test_uploaded_fhir_copy_names_the_fhir_demo_dataset_at_its_physionet_version(
    bge_small, kaggle, tmp_path, no_hosted_endpoint
):
    received = upload_fhir(bge_small, kaggle, tmp_path)
    files = sorted(path for path in received.rglob("*") if path.is_file())
    # The arrangement: the push reached the fake and sent the texts.
    assert (received / "texts.jsonl") in files
    sent = re.sub(r"\s+", " ", "\n".join(path.read_text(encoding="utf-8") for path in files))
    assert NAMED_WITH_ITS_VERSION.search(sent) is not None


# The fills of the tuning grid's texts, with no finished tune (Data flow, Tuning 2, and the ruling of "Round 3").

PAYMENTS = "w-rest/payments.json"
PAYMENTS_MARKER = "Quillfeather"
PAYMENTS_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Payments ledger", "version": "1.0.0"},
    "paths": {
        "/refunds": {
            "post": {
                "operationId": "createRefund",
                "summary": f"{PAYMENTS_MARKER} refund of a captured payment",
                "responses": {"201": {"description": "Created"}},
            }
        }
    },
}
PAYMENTS_GOLD = FieldGold(
    places=(Place(document=PAYMENTS, pointer="/paths/~1refunds/post/operationId"),), answer="createRefund"
)
CERT_QUESTION = question("q-cert")
PATIENT_QUESTION = question("q-patient", fmt="fhir", kind="deep_fact", document=PATIENT, gold=PATIENT_GOLD)
PAYMENTS_QUESTION = question("q-payments", fmt="openapi-large", kind="deep_fact", document=PAYMENTS, gold=PAYMENTS_GOLD)
GRID_QUESTIONS = (CERT_QUESTION, PATIENT_QUESTION, PAYMENTS_QUESTION)
# What run 1's grid sweeps (spec Behaviour 12-14): the standard default, every standard pipeline, and jsonrag.
GRID = Selection(standard=(STANDARD_DEFAULT, *STANDARD_PIPELINES), has_recipe=False, has_jsonrag=True)
STORED_DEFAULT = Selection(standard=(STANDARD_DEFAULT,), has_recipe=False, has_jsonrag=False)
# The Kaggle routes of the fill command's `--route open|odbl`.
KAGGLE_ROUTES = {"open", "odbl"}


@pytest.fixture
def grid_sweeper(tmp_path, hash_embedder, no_hosted_endpoint):
    """A sweeper over the fixture documents and one document of a restricted workload (W-REST), caching under
    tmp/cache."""
    sweeper = build_sweeper(tmp_path, hash_embedder)
    path = tmp_path / "corpus" / PAYMENTS
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(PAYMENTS_DOCUMENT), encoding="utf-8")
    return sweeper


def routes_holding(texts, marker):
    return {route for route, listed in texts.items() if any(marker in text for text in listed)}


def test_fill_texts_cover_every_text_the_tuning_grid_asks_for(grid_sweeper):
    asked = {text for item in GRID_QUESTIONS for text in grid_sweeper.view_texts(item, GRID)}
    assert asked
    listed = {text for texts in run_texts(grid_sweeper, GRID_QUESTIONS).values() for text in texts}
    assert asked - listed == set()


def test_fill_texts_list_fhir_under_the_odbl_route(grid_sweeper):
    assert routes_holding(run_texts(grid_sweeper, GRID_QUESTIONS), PATIENT_MARKER) == {"odbl"}


def test_fill_texts_list_a_restricted_workload_under_no_kaggle_route(grid_sweeper):
    holding = routes_holding(run_texts(grid_sweeper, GRID_QUESTIONS), PAYMENTS_MARKER)
    assert (bool(holding), holding & KAGGLE_ROUTES) == (True, set())


@pytest.fixture
def filled_here(grid_sweeper, hash_embedder, tmp_path):
    """The fill that embeds here, run with no TUNE directory anywhere: the cache before it missed both the restricted
    workload's and the open document's standard-default texts. The cache and the two lists of keys."""
    assert not (tmp_path / "tune").exists()
    restricted = grid_sweeper.view_texts(PAYMENTS_QUESTION, STORED_DEFAULT)
    open_texts = [text for text in grid_sweeper.view_texts(CERT_QUESTION, STORED_DEFAULT) if text not in restricted]
    restricted_keys = [make_cache_key(hash_embedder, "document", text) for text in restricted]
    open_keys = [make_cache_key(hash_embedder, "document", text) for text in open_texts]
    assert (bool(restricted), bool(open_texts)) == (True, True)
    assert all(vector is None for vector in FileEmbeddingCache(tmp_path / "cache").get(restricted_keys + open_keys))
    records = QuestionRecords(seed=7, questions=GRID_QUESTIONS, dropped=())
    fill(Fill(cache=tmp_path / "cache", kaggle=None), records, hash_embedder, grid_sweeper)
    return FileEmbeddingCache(tmp_path / "cache"), restricted_keys, open_keys


def test_fill_here_embeds_the_restricted_workloads_texts_into_the_cache(filled_here):
    cache, restricted_keys, _ = filled_here
    assert [vector is None for vector in cache.get(restricted_keys)] == [False] * len(restricted_keys)


def test_fill_here_embeds_no_open_text_on_this_machine(filled_here):
    cache, _, open_keys = filled_here
    assert [vector is None for vector in cache.get(open_keys)] == [True] * len(open_keys)
