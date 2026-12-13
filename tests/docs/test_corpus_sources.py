"""Where the corpus documents come from, so that a clone without the author's notes can fetch them: the corpus README on
the deleted Brightspace collections, the committed list of the CRD and CycloneDX documents of the final comparison, the
committed questions of the CRD unit experiment, and the suite's own paths.

The versions and licences are those ticket #199 gives. An entry of the list is found by the file name of its target,
the name the document has once fetched. The digests are read for their form: that they are the digests of the bytes is
what the fetch checks.
"""

import json
import re
from pathlib import PurePosixPath

import pytest
from page_text import find_paragraphs
from test_repository_licences import ROOT, list_tracked_files

CORPUS = ROOT / "eval" / "corpus"
SOURCE_LIST = "crd_cyclonedx_sources.lock.json"
CRD_UNITS = CORPUS / "annotations" / "crd-units"
DOCUMENTS = (
    "argocd_install.yaml",
    "cdx_juice.json",
    "cdx_keycloak.json",
    "certmanager_install.yaml",
    "prometheuses_crd.yaml",
)


def read_entries():
    """The entries of the source list, by the file name of their target."""
    entries = json.loads((CORPUS / SOURCE_LIST).read_text(encoding="utf-8"))["entries"]
    return {PurePosixPath(entry["target"]).name: entry for entry in entries}


def test_corpus_readme_says_the_brightspace_upstream_is_deleted():
    readme = (CORPUS / "README.md").read_text(encoding="utf-8")
    assert find_paragraphs(readme, r"\bBrightspace\b", r"\bdeleted\b", r"2026-12-13") != []


@pytest.mark.parametrize(
    "collection", ["Brightspace__Test-Data-Setup", "Brightspace__Data-Hub", "Brightspace__Notification-Settings"]
)
def test_corpus_readme_names_each_collection_whose_upstream_is_deleted(collection):
    assert collection in (CORPUS / "README.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "version", "licence"),
    [
        pytest.param("argocd_install.yaml", "v2.12.0", "Apache-2.0", id="argo-cd"),
        pytest.param("certmanager_install.yaml", "v1.15.0", "Apache-2.0", id="cert-manager"),
        pytest.param("cdx_juice.json", "v11.1.2", "CC0-1.0", id="juice-shop"),
        pytest.param("cdx_keycloak.json", "10.0.2", "CC0-1.0", id="keycloak"),
    ],
)
def test_source_list_gives_the_version_licence_and_address_of_each_document(name, version, licence):
    entry = read_entries()[name]
    assert (entry["licence"], entry["raw_url"].startswith("https://")) == (licence, True)
    assert version in json.dumps(entry)


@pytest.mark.parametrize("name", DOCUMENTS)
def test_source_list_gives_a_sha256_for_each_document(name):
    assert re.fullmatch(r"[0-9a-f]{64}", read_entries()[name]["sha256"])


@pytest.mark.parametrize("page", ["eval/corpus/README.md", "docs/experiments/final-comparison.md"])
def test_page_points_to_the_source_list(page):
    assert SOURCE_LIST in (ROOT / page).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "keys"),
    [
        pytest.param("questions.jsonl", {"id", "question"}, id="questions"),
        pytest.param("fields.jsonl", {"id", "kind", "gold"}, id="fields"),
    ],
)
def test_crd_unit_annotations_are_committed_as_json_lines_with_the_keys_the_tests_read(name, keys):
    """Held as a file, not as a count: the artifact holds the data fact (docs/CONTEXT.md), the test that it is there and
    reads."""
    path = CRD_UNITS / name
    assert path.is_file()
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert lines != []
    records = [json.loads(line) for line in lines]
    assert [sorted(keys - set(record)) for record in records if not keys <= set(record)] == []


@pytest.mark.parametrize("marker", [r"\bArgo", r"\bcert-manager\b", r"\bprometheus", r"\bApache-2\.0\b"])
def test_crd_unit_annotations_credit_each_source(marker):
    """The credit is the annotations' NOTICE, in the paragraph that speaks of the crd-units files; the other
    paragraphs, which credit the Postman collections, are not read."""
    notice = (CORPUS / "annotations" / "NOTICE").read_text(encoding="utf-8")
    assert find_paragraphs(notice, r"\bcrd[- ]units\b", marker) != []


def test_crd_documents_are_not_committed():
    names = {PurePosixPath(path).name for path in list_tracked_files() if path.startswith("eval/corpus/")}
    assert names & set(DOCUMENTS) == set()


def test_no_test_names_the_working_notes_directory():
    """The directory's name is matched by a pattern that does not hold it, so that this file is read too."""
    files = sorted((ROOT / "tests").rglob("*.py"))
    assert files != []
    naming = [path for path in files if re.search(r"[.]epf3\b", path.read_text(encoding="utf-8"))]
    assert [str(path.relative_to(ROOT)) for path in naming] == []
