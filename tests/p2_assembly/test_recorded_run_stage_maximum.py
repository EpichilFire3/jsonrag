"""A recorded run's manifest holds stage 2a's maximum (.spec/p2-assembly-card.md, Addendum 9, requirement 81: "Both
maximums are written into the run manifest"; stage 2a's maximum is 300 minutes, Addendum 12; ticket #85 criterion 5, #89).

recorded_run.start begins a recorded run (Options with no base URL) and end_run writes its manifest. As in
test_recorded_run_key_and_balance.py, recorded_run.REPO points at a clean toy repository (tests/conftest.py, toy_repo)
whose integration branch is `development`, recorded_run.KEYS at a temporary file holding a fake key (the real key file
is never read), and OpenRouter's URL at the loopback provider stub, which answers GET /credits with USD 10 unspent.
refuse_off_loopback refuses any connection off this machine. The run's directory is an empty results/ directory inside
the toy repository, and the run is ended stopped with no paid call.
"""

from types import SimpleNamespace

import pytest

from jsonrag_eval.routing import DEFAULT_URLS
from p2_assembly.contracts import Manifest
from p2_assembly.recorded_run import MANIFEST, Options, end_run, start

KEY_NAME = "OPENROUTER_API_KEY"
FAKE_KEY = "sk-or-v1-fake-key-85-never-a-real-one-0123456789abcdef"
HUB_OFFLINE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
TOTAL_CREDITS = 10.0
STOP_STAGE = "dry run"
STOP_REASON = "a stop the test arranges"


@pytest.fixture
def recorded(tmp_path, toy_repo, provider_stub, refuse_off_loopback, monkeypatch):
    """A recorded run's setting: REPO at the clean toy repository, KEYS at a temporary file holding FAKE_KEY, OpenRouter
    at the stub, no key in the environment and Hugging Face offline; its Options write into the empty results/
    directory inside the toy repository."""
    directory = toy_repo.path / "results"
    directory.mkdir()
    keys = tmp_path / "keys" / "keys.env"
    keys.parent.mkdir()
    keys.write_text(f"{KEY_NAME}={FAKE_KEY}\n", encoding="utf-8")
    monkeypatch.setattr("p2_assembly.recorded_run.REPO", toy_repo.path)
    monkeypatch.setattr("p2_assembly.recorded_run.KEYS", keys)
    monkeypatch.setitem(DEFAULT_URLS, "openrouter", provider_stub.base_url)
    monkeypatch.delenv(KEY_NAME, raising=False)
    for name in HUB_OFFLINE:
        monkeypatch.setenv(name, "1")
    return SimpleNamespace(stub=provider_stub, directory=directory, options=Options(directory=directory))


@pytest.fixture
def ended_run(recorded):
    """The recorded run started at USD 10 unspent and ended stopped with no paid call: the manifest end_run returns and
    the run's directory."""
    recorded.stub.answer_credits_always(TOTAL_CREDITS, 0.0)
    run, is_checked = start(recorded.options, lambda _line: None)
    manifest = end_run(run, "stopped", STOP_STAGE, STOP_REASON, is_checked)
    return SimpleNamespace(manifest=manifest, directory=recorded.directory)


def test_recorded_run_manifest_holds_stage_2a_maximum_of_300_minutes(ended_run):
    assert ended_run.manifest.stage_2a_maximum_minutes == 300


def test_recorded_run_manifest_written_in_its_directory_holds_stage_2a_maximum(ended_run):
    text = (ended_run.directory / MANIFEST).read_text(encoding="utf-8")
    assert Manifest.model_validate_json(text).stage_2a_maximum_minutes == 300
