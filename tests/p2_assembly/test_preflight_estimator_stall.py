"""The stage 2a estimator runs under the stall rule inside the no-spend preflight (.spec/p2-assembly-card.md, Addendum 9,
requirement 82; requirements 40 and 46; ticket #85 criterion 4).

The estimator runs under the stall rule of requirements 40 and 46, as every other preflight step does. A unit with no
progress for 10 minutes stops the preflight, which fails before any paid call. run_preflight's `clock` is the one the
stage 2a estimator times its units on and its stall rule reads.

The preflight runs once for the module, on the committed experiments/phase_2/P2-assembly/plan_2b.json and the built
corpus, read-only data read for real, with stage 2a restricted to the small W-GURU document
sheetlabs.com__vedic-society__1.2__swagger.yaml, as in test_no_spend_preflight.py. Its clock moves 601 seconds, a
second past the 10-minute stall time, at every read, from whichever thread reads it: any two readings are at least 601
seconds apart, so every unit the estimator times runs for more than 10 minutes with no progress in between. Every
IPv4 and IPv6 connection Python opens during the preflight is refused and noted by the shared guard (refuse_connections,
tests/conftest.py), so a paid call would fail the run and show in the notes. Both Hugging Face variables are unset
before it runs; the preflight sets them offline itself.
"""

import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from build_once import build_once

from p2_assembly.gates import read_gate_record
from p2_assembly.preflight import PreflightFailed, PreflightRecord, run_preflight

pytestmark = pytest.mark.slow  # the preflight runs over the committed plan and the built corpus

CHECKOUT = Path(__file__).resolve().parents[2]
COMMITTED_PLAN = CHECKOUT / "experiments" / "phase_2" / "P2-assembly" / "plan_2b.json"
SMALL_W_GURU = "sheetlabs.com__vedic-society__1.2__swagger.yaml"
HUB_OFFLINE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
# Requirement 40: no progress for 10 minutes counts as stalled; each reading is a second past it.
PAST_THE_STALL_TIME = 601.0


class StalledClock:
    """A clock that moves PAST_THE_STALL_TIME seconds at every read, from any thread."""

    def __init__(self) -> None:
        self.now = 0.0
        self.lock = threading.Lock()

    def __call__(self) -> float:
        with self.lock:
            self.now += PAST_THE_STALL_TIME
            return self.now


def run_stalled_preflight(corpus_root, tmp_path_factory, refuse_connections):
    """The preflight over the committed plan and the small W-GURU document on a StalledClock, with every connection
    refused: whether it raised PreflightFailed, the connections it attempted, its directory and its ceiling path."""
    root = tmp_path_factory.mktemp("stalled-preflight")
    directory = root / "preflight"
    directory.mkdir()
    ceiling = root / "ceiling.json"
    reported = []
    has_failed = False
    with pytest.MonkeyPatch.context() as patch:
        attempts = refuse_connections(patch)
        for name in HUB_OFFLINE:
            patch.delenv(name, raising=False)
        try:
            run_preflight(
                COMMITTED_PLAN,
                directory,
                ceiling,
                corpus=corpus_root,
                documents=[SMALL_W_GURU],
                report=reported.append,
                clock=StalledClock(),
            )
        except PreflightFailed:
            has_failed = True
    return SimpleNamespace(has_failed=has_failed, attempts=list(attempts), directory=directory, ceiling=ceiling)


@pytest.fixture(scope="module")
def stalled_preflight(corpus_root, tmp_path_factory, refuse_connections):
    """The stalled preflight, run once across the xdist workers."""
    return build_once(
        tmp_path_factory,
        "p2-preflight-estimator-stall",
        lambda: run_stalled_preflight(corpus_root, tmp_path_factory, refuse_connections),
    )


@pytest.fixture(scope="module")
def stalled_preflight_records(stalled_preflight, list_record_files):
    """The records the stalled preflight wrote in its directory, read as preflight records."""
    return [read_gate_record(PreflightRecord, path) for path in list_record_files(stalled_preflight.directory)]


def test_estimator_unit_with_no_progress_for_10_minutes_fails_the_preflight(stalled_preflight):
    assert stalled_preflight.has_failed is True


def test_preflight_stopped_by_a_stalled_estimator_records_a_failure_and_no_paid_call(stalled_preflight_records):
    assert [(record.has_passed, record.paid_calls) for record in stalled_preflight_records] == [(False, 0)]


def test_preflight_stopped_by_a_stalled_estimator_opens_no_network_connection(stalled_preflight):
    assert stalled_preflight.attempts == []
