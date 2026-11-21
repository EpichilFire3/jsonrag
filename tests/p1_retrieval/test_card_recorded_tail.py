"""What the card's recorded run writes when it ends stopped or partial, through the runner's record step
(ticket #31, criteria 11 and 12; .spec/p1-retrieval-build.md, Behaviour 14, Failure 18 and 19; harness
core requirements 40 and 42): the finished cells' tables and a manifest whose status is `stopped` or
`partial`, no R analysis output and no VERDICT.md, because the decision rule needs every cell. A run that
failed a cell and was then stopped by the cap is `stopped` (ruling R9).

record takes the run, its Outcome, the RunEnd the entry point builds and the permit check_recordable
gave. The card's entry point cannot be started on a recorded path in a test (Bundle, round 2, N1), so
the permit here is built for the HEAD of the checkout the runner is imported from, as
tests/runs/test_run_outputs.py builds one for its toy repository, and the run is built from a
configuration whose re-check points at the loopback provider stub. Nothing here embeds or calls the stub.

The spec names the manifest by its reader, not a file: it is whatever RunManifest's reader accepts among
the files under the directory. The verdict is any file whose name holds "verdict", in any case; the R
analysis's outputs are the analysis_*.tsv files p1_retrieval.verdict reads (analysis_effects.tsv,
analysis_pairs.tsv, analysis_simple_effects.tsv, analysis_models.tsv).
"""

import subprocess

import pytest
from pydantic import ValidationError

from jsonrag_eval.contracts import FailedCell, RunManifest
from jsonrag_eval.runs import RunEnd, RunPermit
from jsonrag_eval.spend import CostLog
from p1_retrieval.decision import COMPARATOR
from p1_retrieval.run import REPO, CardRun, Config, Outcome, RecheckConfig, record

CAP_USD = 2.50
PROVIDER_ERROR = "HTTP 503 Service Unavailable: No endpoints available for this model"
FAILED = FailedCell(cell=COMPARATOR.id, error=PROVIDER_ERROR)
ANALYSIS_TIMEOUT = 600.0

# Each ending as (Outcome status, the RunEnd's changes, the manifest status the run ends with).
ENDINGS = [
    pytest.param("stopped", {"stopped": True}, (), "stopped", id="stopped-by-the-cap"),
    pytest.param("partial", {"failed_cells": (FAILED,)}, (FAILED,), "partial", id="partial-after-a-failed-cell"),
    pytest.param(
        "stopped",
        {"failed_cells": (FAILED,), "stopped": True},
        (FAILED,),
        "stopped",
        id="stopped-after-a-failed-cell",
    ),
]


def read_head(repo):
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()


def parse_manifest(content):
    try:
        return RunManifest.model_validate_json(content)
    except ValidationError:
        return None


def read_manifest_statuses(directory):
    """The status of every manifest written under the directory."""
    manifests = [
        parse_manifest(path.read_bytes().decode("utf-8", errors="replace"))
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    ]
    return [manifest.status for manifest in manifests if manifest is not None]


def list_verdict_files(directory):
    return sorted(path.name for path in directory.rglob("*") if path.is_file() and "verdict" in path.name.lower())


def list_analysis_outputs(directory):
    return sorted(path.name for path in directory.rglob("analysis_*") if path.is_file())


@pytest.fixture
def end_run(tmp_path, run_directory, provider_stub, run_end_fields, monkeypatch):
    """Record one ending of a card run into run_directory and return what record returned."""
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    keys = tmp_path / "keys.env"
    keys.write_text("RECHECK_API_KEY=sk-stub-recheck\n", encoding="utf-8")
    config = Config(
        directory=str(run_directory),
        cache=str(tmp_path / "embedding-cache"),
        budget_minutes=240,
        rulings=(),
        ledgers=(),
        recheck=RecheckConfig(
            provider="local",
            base_url=provider_stub.base_url,
            model="openai/text-embedding-3-large",
            revision="stub-recorded",
            input_limit=8191,
            data_collection="deny",
            cap_usd=CAP_USD,
            price_per_token=1.3e-7,
            keys=str(keys),
            key="RECHECK_API_KEY",
        ),
        scratch=None,
    )
    cost_log = CostLog(tmp_path / "costs.tsv", hard_cap=CAP_USD)
    run = CardRun(config, cost_log, [].append)
    permit = RunPermit(commit=read_head(REPO))

    def end(status, changes, failed):
        outcome = Outcome(status=status, summaries=[], rows={}, failed=list(failed), measured={})
        return record(run, outcome, RunEnd(**run_end_fields(**changes)), permit, run_directory, ANALYSIS_TIMEOUT)

    return end


@pytest.mark.parametrize(("status", "changes", "failed", "manifest_status"), ENDINGS)
def test_recorded_run_that_did_not_complete_keeps_its_status(status, changes, failed, manifest_status, end_run):
    assert end_run(status, changes, failed).status == manifest_status


@pytest.mark.parametrize(("status", "changes", "failed", "manifest_status"), ENDINGS)
def test_recorded_run_that_did_not_complete_writes_a_manifest_with_its_status(
    status, changes, failed, manifest_status, end_run, run_directory
):
    end_run(status, changes, failed)
    assert read_manifest_statuses(run_directory) == [manifest_status]


@pytest.mark.parametrize(("status", "changes", "failed", "manifest_status"), ENDINGS)
def test_recorded_run_that_did_not_complete_writes_no_verdict(
    status, changes, failed, manifest_status, end_run, run_directory
):
    end_run(status, changes, failed)
    assert list_verdict_files(run_directory) == []


@pytest.mark.parametrize(("status", "changes", "failed", "manifest_status"), ENDINGS)
def test_recorded_run_that_did_not_complete_runs_no_analysis(
    status, changes, failed, manifest_status, end_run, run_directory
):
    end_run(status, changes, failed)
    assert list_analysis_outputs(run_directory) == []
