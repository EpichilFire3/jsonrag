"""Where run 1 embeds a document's texts (jsonrag_eval.sweep_embedding.kaggle_route and odbl_filler).

Spec items (final-comparison-rerun): the technical constraint that FHIR's MIMIC-IV-on-FHIR demo data is open data (ODbL
v1.0) and any copy uploaded for embedding keeps the ODbL notice, while the other restricted workloads keep their data class;
Data flow, Tuning 2 (new pieces embedded with bge-base, open data on a Kaggle GPU); and the ticket's criterion that FHIR
may go to Kaggle with the ODbL notice while a document of any other restricted workload is still refused there. The
refusal of a restricted Kaggle fill itself is test_sweep_embedding_routes.py's
test_restricted_kaggle_fill_is_refused_before_anything_reaches_kaggle.

The Kaggle command line is the fake of tests/embedding/fake_kaggle_cli.py, which keeps what a push sent, so nothing reaches
Kaggle. The filler's LocalEmbedder is the shared bge-small fixture; an upload only stages its texts.
"""

import sys
from pathlib import Path

import pytest
from sweep_fixtures import CERTS, PATIENT

from jsonrag_eval.sweep_embedding import kaggle_route, odbl_filler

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
