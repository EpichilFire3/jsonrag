import gzip
import json
import zipfile
from pathlib import Path

from jsonrag_eval.fhir_bundles import write_bundles


def make_demo(path: Path) -> Path:
    resources = [
        {"resourceType": "Patient", "id": "p1"},
        {"resourceType": "Observation", "id": "o1", "subject": {"reference": "Patient/p1"}},
        {"resourceType": "Patient", "id": "p2"},
        {"resourceType": "MedicationRequest", "id": "m1", "subject": {"reference": "Patient/p2"}},
        {"resourceType": "Organization", "id": "org"},
    ]
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "demo/fhir/Mixed.ndjson.gz", gzip.compress("".join(json.dumps(r) + "\n" for r in resources).encode())
        )
    return path


def test_each_patient_becomes_one_bundle_named_by_the_patient(tmp_path: Path) -> None:
    written = write_bundles(make_demo(tmp_path / "demo.zip"), tmp_path / "work", tmp_path / "root")

    assert [p.relative_to(tmp_path / "root").as_posix() for p in written] == ["fhir/p1.json", "fhir/p2.json"]
    first = json.loads(written[0].read_text())
    assert first["resourceType"] == "Bundle"
    assert [e["resource"]["id"] for e in first["entry"]] == ["p1", "o1"]


def test_a_resource_no_patient_owns_is_left_out(tmp_path: Path) -> None:
    written = write_bundles(make_demo(tmp_path / "demo.zip"), tmp_path / "work", tmp_path / "root")

    ids = {e["resource"]["id"] for p in written for e in json.loads(p.read_text())["entry"]}
    assert "org" not in ids
