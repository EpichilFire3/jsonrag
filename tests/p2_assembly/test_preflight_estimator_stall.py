"""The stage 2a estimator runs under the stall rule inside the no-spend preflight (.spec/p2-assembly-card.md, Addendum 9,
requirement 82; requirements 40 and 46; ticket #85 criterion 4).

The estimator runs under the stall rule of requirements 40 and 46, as every other preflight step does. A unit with no
progress for 10 minutes stops the preflight, which fails before any paid call. run_preflight's `clock` is the one the
stage 2a estimator times its units on and its stall rule reads.

The preflight runs once for the module, on the hand plan of tests/p2_assembly/conftest.py (written as JSON) over the pets
corpus, with stage 2a restricted to the pets document, as in test_no_spend_preflight.py, where the same run on the real
clock passes; cheap_preflight loads no tokenizer and no model. Here only the clock differs. It moves 601 seconds, a second
past the 10-minute stall time, each time the preflight reports a line, and at no other time, so the stall rule's progress
calls, one for each unit's end, are 601 seconds apart, and the stall rule, whether its progress call or its watchdog finds
it, stops the estimator only after a unit's line has been printed. The lines printed from the estimator's start are those
that came after the thread running the preflight first read the clock. Because the clock never moves while a unit's work
runs, every unit the estimator times measures 0 seconds, the estimate stays 0, and neither of the estimator's own stops
can fire: the lower bound never exceeds 250 minutes (requirement 82a) and the ceiling never exceeds 300 (requirements 81,
91). The stall rule itself, on a step that makes no call, is checked on run_bounded alone. A failure of this preflight is the stall rule's. Every
IPv4 and IPv6 connection Python opens during the preflight is refused and noted by the shared guard (refuse_connections,
tests/conftest.py), so a paid call would fail the run and show in the notes. Both Hugging Face variables are unset
before it runs; the preflight sets them offline itself.
"""

import json
import threading
from dataclasses import asdict
from types import SimpleNamespace

import pytest

from p2_assembly.gates import read_gate_record
from p2_assembly.preflight import PreflightFailed, PreflightRecord, run_bounded, run_preflight

SMALL_W_GURU = "guru-pets.json"
HUB_OFFLINE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
# Requirement 40: no progress for 10 minutes counts as stalled; each reading is a second past it.
PAST_THE_STALL_TIME = 601.0


class StallingLines:
    """The preflight's report and clock: each reported line moves the clock PAST_THE_STALL_TIME seconds, and every
    thread reads PAST_THE_STALL_TIME seconds per line so far. Each line is kept with how many times the thread that
    built it (the one running the preflight) had read the clock when the line came."""

    def __init__(self) -> None:
        self.line_reads = []
        self.reads = 0
        self.runner = threading.get_ident()
        self.lock = threading.Lock()

    def report(self, _line: str) -> None:
        with self.lock:
            self.line_reads.append(self.reads)

    def __call__(self) -> float:
        with self.lock:
            self.reads += 1 if threading.get_ident() == self.runner else 0
            return PAST_THE_STALL_TIME * len(self.line_reads)

    def count_lines_after_first_read(self) -> int:
        """The lines reported after the thread running the preflight first read the clock: from the estimator's start,
        the only part of the preflight that reads this clock."""
        return sum(1 for reads in self.line_reads if reads > 0)


def run_stalled_preflight(corpus, plan, tmp_path_factory, refuse_connections):
    """The preflight over the hand plan and the pets document, its report and clock a StallingLines, with every
    connection refused: whether it raised PreflightFailed, the connections it attempted, its directory and its ceiling
    path."""
    root = tmp_path_factory.mktemp("stalled-preflight")
    directory = root / "preflight"
    directory.mkdir()
    ceiling = root / "ceiling.json"
    plan_path = root / "plan_2b.json"
    plan_path.write_text(json.dumps(asdict(plan)), encoding="utf-8")
    stalling = StallingLines()
    has_failed = False
    with pytest.MonkeyPatch.context() as patch:
        attempts = refuse_connections(patch)
        for name in HUB_OFFLINE:
            patch.delenv(name, raising=False)
        try:
            run_preflight(
                plan_path,
                directory,
                ceiling,
                corpus=corpus,
                documents=[SMALL_W_GURU],
                report=stalling.report,
                clock=stalling,
            )
        except PreflightFailed:
            has_failed = True
    return SimpleNamespace(
        has_failed=has_failed,
        attempts=list(attempts),
        directory=directory,
        ceiling=ceiling,
        estimator_lines=stalling.count_lines_after_first_read(),
    )


@pytest.fixture(scope="module")
def stalled_preflight(pets_corpus, hand_plan, cheap_preflight, tmp_path_factory, refuse_connections):
    """The stalled preflight."""
    return run_stalled_preflight(pets_corpus, hand_plan, tmp_path_factory, refuse_connections)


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


def test_preflight_prints_the_estimators_progress_line_for_a_unit_before_the_stall_stop(stalled_preflight):
    # Criterion 4: a progress line when each unit ends. The stall comes only after a unit's line has moved the clock,
    # so at least the first unit's line was printed while the estimator ran; how many units end before the stop
    # depends on whether a unit's progress call comes before or after its line, which the spec does not say.
    assert stalled_preflight.estimator_lines >= 1


def test_a_step_with_no_progress_for_10_minutes_fails_naming_the_step_and_its_input():
    now = [0.0]

    def stall(progress):
        now[0] = 601.0
        progress("the unit that ends")

    with pytest.raises(PreflightFailed, match=r"2a step estimator stalled on the sampled units: stopped \(stalled\)"):
        run_bounded("2a", "estimator", "the sampled units", stall, clock=lambda: now[0])
