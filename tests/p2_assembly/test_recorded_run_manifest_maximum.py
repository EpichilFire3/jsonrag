"""A recorded run's manifest holds both stages' maximums (.spec/p2-assembly-card.md, Addendum 9 Behaviour 81: "Both
maximums are written into the run manifest"; each stage's maximum is 300 minutes, Addendum 12 for stage 2a and
Addendum 13 requirement 94 for stage 2b; ticket #85 criterion 5, #89).

recorded_run.end_run writes manifest.json (recorded_run.MANIFEST) in the run directory whenever the run ends: complete,
stopped, or partial for a pause. Each end is a rehearsal started by recorded_run.start bound for the provider stub
standing in for OpenRouter (openrouter_stub: every pinned model answered by its pinned provider, each pinned endpoint
listed at no cost, a standing balance of USD 10) into an empty scratch directory, stage 2a limited to one small W-GURU
document, then ended at once by end_run, as test_recorded_run_rehearsal.py ends one. recorded_run.KEYS points at a file
that does not exist (a rehearsal reads no key), Hugging Face is held offline, and refuse_off_loopback refuses any
connection off this machine's loopback.
"""

import pytest

from p2_assembly.recorded_run import MANIFEST, Manifest, Options, end_run, start

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

# Behaviour 81: both maximums.
MAXIMUM_MINUTES = 300
SMALL_W_GURU = "sheetlabs.com__vedic-society__1.2__swagger.yaml"
HUB_OFFLINE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
END_STAGE = "stage 2b"
END_REASON = "an end the test arranges"

ENDS = [
    pytest.param("complete", id="complete"),
    pytest.param("stopped", id="stopped"),
    pytest.param("partial", id="partial"),
]


@pytest.fixture
def end_rehearsal(tmp_path, openrouter_stub, monkeypatch):
    """End a rehearsal started into an empty scratch directory with the status given: the manifest it wrote, as read
    back from manifest.json."""
    monkeypatch.setattr("p2_assembly.recorded_run.KEYS", tmp_path / "no-keys" / "keys.env")
    for name in HUB_OFFLINE:
        monkeypatch.setenv(name, "1")
    directory = tmp_path / "scratch"
    directory.mkdir()

    def end(status):
        options = Options(directory=directory, base_url=openrouter_stub.base_url, documents=(SMALL_W_GURU,))
        run, is_checked = start(options, lambda _line: None)
        end_run(run, status, END_STAGE, END_REASON, is_checked)
        return Manifest.model_validate_json((directory / MANIFEST).read_text(encoding="utf-8"))

    return end


@pytest.mark.parametrize("status", ENDS)
def test_manifest_holds_both_stage_maximums_of_300_minutes(status, end_rehearsal):
    manifest = end_rehearsal(status)
    assert (manifest.stage_2a_maximum_minutes, manifest.stage_2b_maximum_minutes) == (MAXIMUM_MINUTES, MAXIMUM_MINUTES)
