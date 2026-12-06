"""The sweep's recording gate and manifest (jsonrag_eval.sweep_run.recording_permit, recording_label, record_manifest).

Spec items (final-comparison): the technical constraint "Results are recorded only from a clean tree, with a manifest
naming the commit"; Verification (a rerun from the recorded commit and question records reproduces the sweep's
figures exactly). The repository is the shared toy_repo fixture; every output directory is inside the test's temporary
directory, never under results/. The manifest is read back through RunManifest's reader (tests/run_files.py).
"""

import pytest
from run_files import parse_manifest

from jsonrag_eval.runs import RunRefused
from jsonrag_eval.sweep_run import record_manifest, recording_label, recording_permit

ARGV = ["held-out", "--label", "product-v1"]
MODELS = {"embedder": "BAAI/bge-base-en-v1.5"}


@pytest.fixture
def output(tmp_path):
    """An empty output directory outside the toy repository."""
    directory = tmp_path / "sweep-output"
    directory.mkdir()
    return directory


def manifests_under(directory):
    """Every manifest a file under directory holds, read through RunManifest's reader."""
    found = [parse_manifest(path.read_bytes()) for path in directory.rglob("*") if path.is_file()]
    return [manifest for manifest in found if manifest is not None]


def test_scratch_run_has_no_permit(toy_repo, output):
    assert recording_permit(True, toy_repo.path, output) is None


def test_recorded_run_on_a_clean_tree_gets_a_permit_for_head(toy_repo, output):
    assert recording_permit(False, toy_repo.path, output).commit == toy_repo.head()


def test_recorded_run_output_inside_the_repository_does_not_make_the_tree_dirty(toy_repo):
    inside = toy_repo.path / "sweep-output"
    inside.mkdir()
    (inside / "rows.jsonl").write_text("{}\n", encoding="utf-8")
    assert sorted(path.name for path in inside.iterdir()) == ["rows.jsonl"]
    assert recording_permit(False, toy_repo.path, inside).commit == toy_repo.head()


def test_recording_label_names_the_commit(toy_repo, output):
    permit = recording_permit(False, toy_repo.path, output)
    assert toy_repo.head()[:7] in recording_label(permit)


def test_recorded_run_on_a_dirty_tree_is_refused(toy_repo, output):
    toy_repo.modify_tracked_file()
    with pytest.raises(RunRefused):
        recording_permit(False, toy_repo.path, output)


def test_recorded_run_at_a_head_not_reachable_from_development_is_refused(toy_repo, output):
    toy_repo.commit_off_development()
    with pytest.raises(RunRefused):
        recording_permit(False, toy_repo.path, output)


def test_recorded_run_manifest_names_the_commit(toy_repo, output):
    permit = recording_permit(False, toy_repo.path, output)
    assert manifests_under(output) == []
    record_manifest(toy_repo.path, output, permit, ARGV, MODELS)
    assert [manifest.commit for manifest in manifests_under(output)] == [toy_repo.head()]


def test_scratch_run_writes_no_manifest(toy_repo, output):
    record_manifest(toy_repo.path, output, None, ARGV, MODELS)
    assert manifests_under(output) == []
