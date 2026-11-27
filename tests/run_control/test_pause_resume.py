"""Pause records and resume (.epf3/spec/p3-agent-card.md, requirements 46 and 47, and the Pause and resume data
flow; Addendum 1, requirement 70; ticket #99 criteria 1 and 7).

A paused run records its reason and the stage it paused in, and keeps every row. A run paused at a stage's
wall-clock limit resumes with that stage's limit recomputed from its rows so far (remaining projection x 1.25), and a
stall pause restarts under the same recomputed limit. Every resume re-runs the free run-start checks (balance at least
the remaining cap, the drift check) before any paid call, so a run paused on drift cannot resume into paid calls on
changed vectors; a failed check leaves the record in place with nothing continued.

The remaining projection is the whole-stage projection's share of the rows still to do (ledger ruling): with a
1,000-second projection, 40 of 100 rows done leaves 600 seconds, so the limit is 750; none done leaves 1,000 (limit
1,250); 99 done leaves 10 (limit 12.5). The record is written into the test's own directory, beside a rows file the
stage wrote, which the record must leave as it was. The run-start checks are the test's own callables, noting in
`ran` that they ran; the drift case runs the real drift check over the shared arrangement (conftest.py).
"""

import pytest

from jsonrag.run_start import RunStartFailed, check_drift, record_pause, resume_run
from jsonrag.stage_limits import RunPaused

PROJECTION = 1000.0
REMAINING_CAP = 5.0
ROWS = '{"task": "t-001", "success": true}\n{"task": "t-002", "success": false}\n'


def build_checks(ran, balance=10.0):
    """The injected run-start checks, each noting in `ran` that it ran: corpus verification that passes, a balance
    read returning `balance`, and a drift check that passes."""

    def verify_corpus():
        ran.append("corpus")
        return []

    def read_balance():
        ran.append("balance")
        return balance

    def run_drift_check():
        ran.append("drift")

    return {"verify_corpus": verify_corpus, "read_balance": read_balance, "run_drift_check": run_drift_check}


def pause(path, reason="wall clock", rows_done=40, rows_total=100):
    """Record a pause of stage 3a at `path` for `reason`, `rows_done` of `rows_total` rows done."""
    record_pause(
        path, RunPaused(reason, "stage 3a"), rows_done=rows_done, rows_total=rows_total, projection_seconds=PROJECTION
    )


def test_pause_record_holds_the_reason_and_the_stage(tmp_path):
    path = tmp_path / "paused.json"
    pause(path)
    text = path.read_text(encoding="utf-8")
    assert "wall clock" in text
    assert "stage 3a" in text


def test_pause_record_leaves_the_stage_rows_untouched(tmp_path):
    rows = tmp_path / "stage_3a.jsonl"
    rows.write_text(ROWS, encoding="utf-8")
    pause(tmp_path / "paused.json")
    assert rows.read_text(encoding="utf-8") == ROWS


@pytest.mark.parametrize(
    ("reason", "rows_done", "limit_seconds"),
    [
        pytest.param("wall clock", 0, 1250.0, id="wall-clock-none-done"),
        pytest.param("wall clock", 40, 750.0, id="wall-clock-40-of-100"),
        pytest.param("wall clock", 99, 12.5, id="wall-clock-99-of-100"),
        pytest.param("stall", 40, 750.0, id="stall-40-of-100"),
    ],
)
def test_resume_recomputes_the_wall_clock_limit_from_the_rows_still_to_do(tmp_path, reason, rows_done, limit_seconds):
    path = tmp_path / "paused.json"
    pause(path, reason=reason, rows_done=rows_done)
    limits = resume_run(path, remaining_cap=REMAINING_CAP, **build_checks([]))
    assert limits.limit_seconds == pytest.approx(limit_seconds)


def test_resume_removes_the_pause_record(tmp_path):
    path = tmp_path / "paused.json"
    pause(path)
    resume_run(path, remaining_cap=REMAINING_CAP, **build_checks([]))
    assert path.exists() is False


def test_resume_runs_the_run_start_checks_again(tmp_path):
    path = tmp_path / "paused.json"
    pause(path)
    ran = []
    resume_run(path, remaining_cap=REMAINING_CAP, **build_checks(ran))
    assert (sorted(ran), ran[-1]) == (["balance", "corpus", "drift"], "drift")


def fail_on_drift():
    """A drift check that fails, as a drift check's pause."""
    raise RunPaused("drift", "drift check")


def test_resume_refused_for_a_balance_below_the_remaining_cap_keeps_the_pause_record(tmp_path):
    path = tmp_path / "paused.json"
    pause(path)
    with pytest.raises(RunStartFailed):
        resume_run(path, remaining_cap=REMAINING_CAP, **build_checks([], balance=4.99))
    assert path.exists() is True


def test_resume_refused_by_a_failed_drift_check_keeps_the_pause_record(tmp_path):
    path = tmp_path / "paused.json"
    pause(path)
    checks = {**build_checks([]), "run_drift_check": fail_on_drift}
    with pytest.raises(RunPaused):
        resume_run(path, remaining_cap=REMAINING_CAP, **checks)
    assert path.exists() is True


def test_resume_of_a_drift_pause_with_vectors_still_moved_pauses_again_with_reason_drift(tmp_path, drift_arrangement):
    path = tmp_path / "paused.json"
    pause(path, reason="drift")
    arranged = drift_arrangement(
        {"GET /owners": [1.0, 0.0, 0.0], "GET /pets/{petId}": [0.0, 1.0, 0.0]},
        {"GET /owners": [1.0, 0.0, 0.0], "GET /pets/{petId}": [0.019999, 0.9998, 0.0]},
    )

    def run_drift_check():
        check_drift(arranged.embedder, arranged.cache, arranged.texts, "document")

    with pytest.raises(RunPaused) as paused:
        resume_run(
            path,
            verify_corpus=lambda: [],
            read_balance=lambda: 10.0,
            remaining_cap=REMAINING_CAP,
            run_drift_check=run_drift_check,
        )
    assert paused.value.reason == "drift"
