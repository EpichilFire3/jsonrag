"""Pause records and resume (.epf3/spec/p3-agent-card.md, requirements 46 and 47, and the Pause and resume data
flow; Addendum 1, requirement 70; ticket #99 criteria 1 and 7; the user's rulings on #99).

A paused run records its reason and the stage it paused in, keeps every row, and keeps the stage's elapsed time. On
resume after a wall-clock pause the stage's limit is re-projected from the measured pace of its rows so far: rows left
x seconds per row so far x 1.25, and a stall pause restarts under the same re-projected limit. A stage with no rows
done has no pace, so it keeps only the stall rule. Every resume re-runs the free run-start checks (balance at least
the remaining cap, the drift check) before any paid call, and a failed check leaves the record in place with nothing
continued. A drift pause is terminal: resume_run refuses a record whose reason is drift, whether or not the vectors
still moved, and leaves the record and the rows in place.

The pace is read off the literals: 40 of 100 rows done in 400 seconds is 10 seconds a row, 60 rows left, so the limit
is 60 x 10 x 1.25 = 750; 99 done in 990 seconds leaves 1 row, so 12.5; a stage that ran slower than it was projected
to, 40 rows in 1,200 seconds, is 30 seconds a row, so 60 x 30 x 1.25 = 2,250. The record is written into the test's
own directory, beside a rows file the stage wrote, which the record must leave as it was. The run-start checks are
the shared callables (conftest.py), noting in `ran` that they ran; the drift case runs the real drift check over the
shared arrangement.
"""

import math

import pytest

from jsonrag.run_start import RunStartFailed, record_pause, resume_run
from jsonrag.stage_limits import RunPaused

REMAINING_CAP = 5.0
ROWS = '{"task": "t-001", "success": true}\n{"task": "t-002", "success": false}\n'


def pause(path, reason="wall clock", rows_done=40, rows_total=100, elapsed_seconds=400.0):
    """Record a pause of stage 3a at `path` for `reason`, `rows_done` of `rows_total` rows done in `elapsed_seconds`."""
    record_pause(
        path,
        RunPaused(reason, "stage 3a"),
        rows_done=rows_done,
        rows_total=rows_total,
        elapsed_seconds=elapsed_seconds,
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
    ("reason", "rows_done", "elapsed_seconds", "limit_seconds"),
    [
        pytest.param("wall clock", 40, 400.0, 750.0, id="wall-clock-40-of-100-at-10-seconds-a-row"),
        pytest.param("wall clock", 40, 1200.0, 2250.0, id="wall-clock-40-of-100-slower-at-30-seconds-a-row"),
        pytest.param("wall clock", 99, 990.0, 12.5, id="wall-clock-99-of-100"),
        pytest.param("stall", 40, 400.0, 750.0, id="stall-40-of-100"),
    ],
)
def test_resume_reprojects_the_limit_from_the_pace_of_the_rows_so_far(
    tmp_path, run_start_checks, reason, rows_done, elapsed_seconds, limit_seconds
):
    path = tmp_path / "paused.json"
    pause(path, reason=reason, rows_done=rows_done, elapsed_seconds=elapsed_seconds)
    limits = resume_run(path, remaining_cap=REMAINING_CAP, **run_start_checks([]))
    assert limits.limit_seconds == pytest.approx(limit_seconds)


def test_resume_of_a_stage_with_no_rows_done_keeps_only_the_stall_rule(tmp_path, run_start_checks):
    path = tmp_path / "paused.json"
    pause(path, rows_done=0, elapsed_seconds=120.0)
    limits = resume_run(path, remaining_cap=REMAINING_CAP, **run_start_checks([]))
    assert limits.limit_seconds == math.inf


def test_resume_removes_the_pause_record(tmp_path, run_start_checks):
    path = tmp_path / "paused.json"
    pause(path)
    resume_run(path, remaining_cap=REMAINING_CAP, **run_start_checks([]))
    assert path.exists() is False


def test_resume_runs_the_run_start_checks_again(tmp_path, run_start_checks):
    path = tmp_path / "paused.json"
    pause(path)
    ran = []
    resume_run(path, remaining_cap=REMAINING_CAP, **run_start_checks(ran))
    assert (sorted(ran), ran[-1]) == (["balance", "corpus", "drift"], "drift")


def fail_on_drift():
    """A drift check that fails, as a drift check's pause."""
    raise RunPaused("drift", "drift check")


def test_resume_refused_for_a_balance_below_the_remaining_cap_keeps_the_pause_record(tmp_path, run_start_checks):
    path = tmp_path / "paused.json"
    pause(path)
    with pytest.raises(RunStartFailed):
        resume_run(path, remaining_cap=REMAINING_CAP, **run_start_checks([], balance=4.99))
    assert path.exists() is True


def test_resume_refused_by_a_failed_drift_check_keeps_the_pause_record(tmp_path, run_start_checks):
    path = tmp_path / "paused.json"
    pause(path)
    checks = {**run_start_checks([]), "run_drift_check": fail_on_drift}
    with pytest.raises(RunPaused):
        resume_run(path, remaining_cap=REMAINING_CAP, **checks)
    assert path.exists() is True


def test_resume_of_a_drift_record_is_refused_when_the_vectors_still_moved(tmp_path, run_start_checks, moved_drift):
    path = tmp_path / "paused.json"
    rows = tmp_path / "stage_3a.jsonl"
    rows.write_text(ROWS, encoding="utf-8")
    pause(path, reason="drift")
    checks = {**run_start_checks([]), "run_drift_check": moved_drift.check}
    with pytest.raises(RunStartFailed):
        resume_run(path, remaining_cap=REMAINING_CAP, **checks)
    assert (path.exists(), rows.read_text(encoding="utf-8")) == (True, ROWS)


def test_resume_of_a_drift_record_is_refused_when_the_vectors_no_longer_move(tmp_path, run_start_checks):
    path = tmp_path / "paused.json"
    rows = tmp_path / "stage_3a.jsonl"
    rows.write_text(ROWS, encoding="utf-8")
    pause(path, reason="drift")
    with pytest.raises(RunStartFailed):
        resume_run(path, remaining_cap=REMAINING_CAP, **run_start_checks([]))
    assert (path.exists(), rows.read_text(encoding="utf-8")) == (True, ROWS)
