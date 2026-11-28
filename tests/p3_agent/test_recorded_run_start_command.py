"""The one start command of the recorded P3 run, through its fake-injectable seam p3_agent.recorded_run.run_recorded
(.epf3/spec/p3-agent-card.md, Addendum 1 requirements 67 and 70 and its Verification line, requirement 47; ticket #107
criteria 3 and 5 and its start command).

run_recorded starts the run in a directory under a cap, resumes it when it paused, or with is_ending ends the pause it is
at. A cap pause resumes only under a raised cap, a drift pause never resumes, and ending marks the run stopped. Its pieces
are the fixture pieces of p3_run_fixtures.py over 12 screen and 100 converge tasks, one model call a task, and the frozen
sets are the fixture sets; no call leaves the machine and nothing is paid. At USD 0.0625 a call (2^-4) the first slice's
128th call brings the log to exactly USD 8.00 and the run pauses at the cap with 128 calls paid (the run is started
under RUN_CAP, USD 8.00, not the run's default at a first start, USD 8.50). A cap of USD c is reached at call 16c, so
under the raised cap RAISED_CAP, USD 8.25, it pauses again at its 132nd call, still in the first slice of 140. Only
paused outcomes are reached: run_recorded builds the run on the process's own clock, and a run that finishes waits for
billing to settle.

A cap the user raised stands when the command runs again with no cap given: from the cap pause, the command under USD
8.25 whose 4th sent call finds the pinned provider down pays 3 calls (131 logged, USD 8.1875) and pauses for the
provider; run again with no cap, it runs under USD 8.25 and pauses at the cap at the 132nd call (under USD 8.00 it would
stop at its first call, 131 logged; under the default USD 8.50 it would run on to the 136th).

A resume on a commit other than the one the run began at is refused before any paid call. The run's commit is the
manifest's (Pieces.build_manifest); the fixture pieces give "a" x 40, and the resume's pieces give "c" x 40. The resume
is under a raised cap, so the cap pause alone would let it run on.
"""

from types import SimpleNamespace

import pytest
from p3_run_fixtures import (
    CAP_TASK_COST,
    TASK_COST,
    build_harness,
    build_pieces,
    build_task_sets,
    flat,
    new_observed,
    provider_down_at,
    read_cost_rows,
    read_rows,
)

from jsonrag.run_start import RunStartFailed
from jsonrag.stage_limits import RunPaused
from p3_agent.recorded_run import run_recorded
from p3_agent.run import Pieces

pytestmark = pytest.mark.usefixtures("no_hosted_endpoint")

RUN_CAP = 8.0
# Above RUN_CAP and apart from the run's default at a first start (USD 8.50); reached at call 132.
RAISED_CAP = 8.25


def fail_on_drift():
    """A drift check that fails, as the drift check's pause."""
    raise RunPaused("drift", "drift check", "w-big text 0003 moved: cosine 0.9990")


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    """Phase 0's harness over the kennels corpus, and the plan it grades a success."""
    return build_harness(tmp_path_factory.mktemp("recorded-corpus"))


def command(directory, index, harness, charge, cap, is_ending=False, check_drift=lambda: None):
    """run_recorded over the fixture pieces in directory, as the start command calls it."""
    observed = new_observed()

    def make_pieces(task_sets, cost_log):
        return build_pieces(directory, index, harness, task_sets, observed, charge=charge, check_drift=check_drift)

    reports = []
    outcome = run_recorded(directory, cap, is_ending, make_pieces, read_sets=build_task_sets, report=reports.append)
    return SimpleNamespace(outcome=outcome, reports=reports)


@pytest.fixture
def cap_paused(tmp_path, kennels_index, harness):
    """The recorded run started under USD 8.00 and paused at the cap; the arguments to run it again."""
    started = command(tmp_path, kennels_index, harness, flat(CAP_TASK_COST), RUN_CAP)
    return SimpleNamespace(directory=tmp_path, index=kennels_index, harness=harness, outcome=started.outcome)


@pytest.fixture
def drift_paused(tmp_path, kennels_index, harness):
    """The recorded run started with a drift check that failed."""
    started = command(tmp_path, kennels_index, harness, flat(TASK_COST), RUN_CAP, check_drift=fail_on_drift)
    return SimpleNamespace(directory=tmp_path, index=kennels_index, harness=harness, outcome=started.outcome)


def test_start_command_runs_until_the_cap_pauses_it(cap_paused):
    outcome = cap_paused.outcome
    assert (outcome.state, outcome.reason, len(read_cost_rows(cap_paused.directory))) == ("paused", "cap", 128)


def test_start_command_again_under_the_same_cap_is_refused(cap_paused):
    with pytest.raises(RunStartFailed):
        command(cap_paused.directory, cap_paused.index, cap_paused.harness, flat(CAP_TASK_COST), RUN_CAP)


def test_start_command_again_under_a_raised_cap_resumes_the_run(cap_paused):
    again = command(cap_paused.directory, cap_paused.index, cap_paused.harness, flat(CAP_TASK_COST), RAISED_CAP)
    outcome = again.outcome
    assert (outcome.state, outcome.reason, len(read_cost_rows(cap_paused.directory))) == ("paused", "cap", 132)


def test_start_command_resumed_pays_no_call_twice(cap_paused):
    command(cap_paused.directory, cap_paused.index, cap_paused.harness, flat(CAP_TASK_COST), RAISED_CAP)
    rows = read_rows(cap_paused.directory)
    distinct = {(row.agent.cell, row.agent.model, row.agent.task) for row in rows}
    assert (len(rows), len(distinct)) == (132, 132)


def test_start_command_ending_a_cap_pause_marks_the_run_stopped(cap_paused):
    ended = command(
        cap_paused.directory, cap_paused.index, cap_paused.harness, flat(CAP_TASK_COST), RUN_CAP, is_ending=True
    )
    assert ended.outcome.state == "stopped"


def test_start_command_ending_a_cap_pause_keeps_every_row(cap_paused):
    command(cap_paused.directory, cap_paused.index, cap_paused.harness, flat(CAP_TASK_COST), RUN_CAP, is_ending=True)
    assert len(read_rows(cap_paused.directory)) == 128


def test_start_command_with_a_failed_drift_check_pauses_on_drift(drift_paused):
    outcome = drift_paused.outcome
    assert (outcome.state, outcome.reason) == ("paused", "drift")


def test_start_command_again_after_a_drift_pause_is_refused_under_a_raised_cap(drift_paused):
    with pytest.raises(RunStartFailed):
        command(drift_paused.directory, drift_paused.index, drift_paused.harness, flat(TASK_COST), RAISED_CAP)


def test_start_command_ending_a_drift_pause_marks_the_run_stopped(drift_paused):
    ended = command(
        drift_paused.directory, drift_paused.index, drift_paused.harness, flat(TASK_COST), RUN_CAP, is_ending=True
    )
    assert ended.outcome.state == "stopped"


CHANGED_COMMIT = "c" * 40
PIECES_FIELDS = (
    "preflight",
    "verify_corpus",
    "read_balance",
    "check_drift",
    "run_stage_3a",
    "connect",
    "prepare",
    "prices",
    "grader",
    "build_manifest",
    "write_verdict",
)


def on_commit(pieces, commit):
    """The same pieces, their manifest naming another commit."""
    given = {name: getattr(pieces, name) for name in PIECES_FIELDS}
    original = pieces.build_manifest

    def build_manifest():
        return original().model_copy(update={"commit": commit})

    given["build_manifest"] = build_manifest
    return Pieces(**given)


def command_on_commit(directory, index, harness, charge, cap, commit):
    """run_recorded over the fixture pieces in directory, their manifest naming commit."""
    observed = new_observed()

    def make_pieces(task_sets, cost_log):
        return on_commit(build_pieces(directory, index, harness, task_sets, observed, charge=charge), commit)

    return run_recorded(directory, cap, False, make_pieces, read_sets=build_task_sets, report=[].append)


def test_start_command_with_no_cap_keeps_the_cap_raised_at_an_earlier_pause(cap_paused):
    directory, index, harness = cap_paused.directory, cap_paused.index, cap_paused.harness
    command(directory, index, harness, provider_down_at(4, CAP_TASK_COST), RAISED_CAP)
    outcome = command(directory, index, harness, flat(CAP_TASK_COST), None).outcome
    assert (outcome.state, outcome.reason, len(read_cost_rows(directory))) == ("paused", "cap", 132)


def test_start_command_resumed_on_a_changed_commit_is_refused(cap_paused):
    with pytest.raises(RunStartFailed):
        command_on_commit(
            cap_paused.directory, cap_paused.index, cap_paused.harness, flat(CAP_TASK_COST), RAISED_CAP, CHANGED_COMMIT
        )


def test_start_command_resumed_on_a_changed_commit_pays_no_call(cap_paused):
    with pytest.raises(RunStartFailed):
        command_on_commit(
            cap_paused.directory, cap_paused.index, cap_paused.harness, flat(CAP_TASK_COST), RAISED_CAP, CHANGED_COMMIT
        )
    assert len(read_cost_rows(cap_paused.directory)) == 128
