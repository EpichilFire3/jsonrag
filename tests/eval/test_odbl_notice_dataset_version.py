"""The ODbL notice of run 1's FHIR fill (jsonrag_eval.sweep_embedding.ODBL and odbl_filler) names the dataset and its
version.

Ticket #192 criterion 4: "Given the ODbL notice in `sweep_embedding`, when it is written into the report and the Kaggle
dataset, then it names the MIMIC-IV Clinical Database Demo on FHIR version as PhysioNet lists it." The dataset's name is
the one the criterion gives. Its version, 2.1.0, is the one the repository's transfer-results NOTICE records for the
MIMIC-IV-on-FHIR demo (tests/docs/test_repository_licences.py); the ledger's ruling says why. The version must sit beside
the name, within 60 characters either side, so that the notice's own licence version (ODbL v1.0) cannot stand for it.

The Kaggle command line is the fake of tests/embedding/fake_kaggle_cli.py, which keeps what a push sent, so nothing reaches
Kaggle. The filler's LocalEmbedder is the shared bge-small fixture; an upload only stages its texts.
"""

import re
import sys
from pathlib import Path

import pytest

from jsonrag_eval.sweep_embedding import ODBL, odbl_filler

FAKE_KAGGLE_CLI = Path(__file__).parents[1] / "embedding" / "fake_kaggle_cli.py"
FILL_NAME = "toy-researcher/jsonrag-fhir-fill"
FHIR_TEXTS = ["Patient Zyxquorvale, born 1970"]
DATASET = re.escape("MIMIC-IV Clinical Database Demo on FHIR")
VERSION = re.escape("2.1.0")
NAMED_WITH_ITS_VERSION = re.compile(rf"{DATASET}.{{0,60}}{VERSION}|{VERSION}.{{0,60}}{DATASET}", re.IGNORECASE)


def collapse(text):
    """The text with every run of white space made one space, so a line break inside the name does not hide it."""
    return re.sub(r"\s+", " ", text)


def test_odbl_notice_names_the_fhir_demo_dataset_at_its_physionet_version():
    assert NAMED_WITH_ITS_VERSION.search(collapse(str(ODBL))) is not None, ODBL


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


def test_uploaded_fhir_copy_names_the_fhir_demo_dataset_at_its_physionet_version(
    bge_small, kaggle, tmp_path, no_hosted_endpoint
):
    filler = odbl_filler(
        bge_small, FILL_NAME, tmp_path / "fill", cli=(sys.executable, str(FAKE_KAGGLE_CLI), str(kaggle))
    )
    filler.upload(FHIR_TEXTS, "document")
    received = kaggle / "received" / "dataset"
    files = sorted(path for path in received.rglob("*") if path.is_file())
    # The arrangement: the push reached the fake and sent the texts.
    assert (received / "texts.jsonl") in files
    sent = collapse("\n".join(path.read_text(encoding="utf-8") for path in files))
    assert NAMED_WITH_ITS_VERSION.search(sent) is not None
