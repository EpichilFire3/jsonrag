"""The P3 run's pause at the cap and its pause on a failed drift check, and the user's two choices at each
(.epf3/spec/p3-agent-card.md, Addendum 1 requirements 64, 67, 68 and 70 and its Verification line, requirements 46 to
48; ticket #107 criteria 3, 5 and 8).

Requirement 67: at the cap the run reports the spend so far, the projection for what is left and the stage it paused in;
the user raises the cap and the run resumes, or ends the run, which keeps its rows, is marked stopped and chooses nothing.
Verification: spend is checked against the cap in force, the cap the run started under unless the user raised it at a
pause; a first start with no cap given runs under USD 8.50 (Addendum 5, requirement 75), and the fixture runs here start
under the fixture cap, USD 8.00, so a raised cap is told apart from both. Requirement 70: a
drift pause reports which texts moved and by how much, cannot be resumed past, and the user ends the run; the run never
re-embeds on its own.

Each run is the fixture run of p3_run_fixtures.py (12 screen tasks, 100 converge tasks, one model call a task). At USD
0.0625 a call (2^-4) the first slice's 128th call brings the log to exactly USD 8.00, the call that reaches the cap returns
and the next one stops: 128 rows. A cap of USD c is reached at call 16c, so resumed under USD 8.50 the 136th call
reaches the raised cap, and under RAISED_CAP, USD 8.25, the 132nd, both still in the first slice of 140 calls. The pinned provider down at the 150th call pauses the screen after 149 rows. The report callable each run
is given keeps what the run reports.

The projection for what is left at that cap pause is priced as the stage gates price it (requirement 67, "the
projection for what is left"; requirement 68, converge priced at the mean per-task cost of the cells that can lead):
the first slice's 12 slots left, the screen's 28 past the slice, and converge without the runner-up, 600 tasks on
DeepSeek and GPT-OSS at the leading cells' measured USD 0.0625 and 300 on Gemma, which the screen does not run, at its
listed prices for the rows' 600 prompt and 100 output tokens (700 x 1e-05 = 0.007). That is 40 x 0.0625 + 600 x
0.0625 + 300 x 0.007 = USD 42.10. The posterity stage is not in it: requirement 65 has it never pause the run, and the
run finishes without it when it does not fit.

A rows file whose final line was cut short, as an interrupt mid-append leaves it, still resumes and pays no call twice:
the cut row's call was paid and its reply cached, so the resume rebuilds it at no cost. From the cap pause (128 calls,
USD 8.00) with the 128th row cut, a resume under USD 8.25 pays calls 129 to 132, the 132nd reaching the raised cap: 132
calls logged and 132 rows, one a slot. Had the cut row's call been paid again, the cap would be reached with 131.

A cap the user raised stands at a later resume with no cap given. From the cap pause, a resume under USD 8.25 whose
4th sent call finds the pinned provider down pays 3 calls (131 logged, USD 8.1875) and pauses for the provider; a
resume with no cap then runs under USD 8.25 and pauses at the cap at the 132nd call. Under the fixture cap, USD 8.00,
it would stop at its first call, 131 logged; under the run's default at a first start, USD 8.50, it would run on to
the 136th.
"""

import re
from types import SimpleNamespace

import pytest
from p3_run_fixtures import (
    CAP_TASK_COST,
    TASK_COST,
    RunClock,
    build_harness,
    build_pieces,
    build_task_sets,
    first_start_cap,
    flat,
    new_observed,
    provider_down_at,
    read_cost_rows,
    read_manifest,
    read_rows,
)

from jsonrag.run_start import RunStartFailed
from jsonrag.stage_limits import RunPaused
from p3_agent.run import CONVERGE_DECISION, SCREEN_DECISION, P3Run, cap_in_force, load_rows
from p3_agent.verdict import ROWS

pytestmark = pytest.mark.usefixtures("no_hosted_endpoint")

MOVED_TEXT = "w-guru text 0007"
MOVED_COSINE = "0.99812"
# USD 8.00 written with any number of decimal zeros, and not part of a longer number.
SPENT_AT_THE_CAP = re.compile(r"(?<![\d.])8\.0+(?!\d)")
# 40 screen slots and 600 converge slots at USD 0.0625, 300 Gemma converge slots at USD 0.007.
LEFT_AT_THE_CAP = 42.1
# Any decimal number in a report.
NUMBER = re.compile(r"\d+(?:\.\d+)?")


def build_reporting_run(directory, index, harness, charge, observed, reports, check_drift=lambda: None, **cap):
    """A P3Run in directory over the fixture pieces, its reports appended to reports."""
    task_sets = build_task_sets()
    pieces = build_pieces(directory, index, harness, task_sets, observed, charge=charge, check_drift=check_drift)
    clock = RunClock()
    cap = first_start_cap(directory, cap)
    return P3Run(directory, task_sets, pieces, clock=clock, sleep=clock.wait_out, report=reports.append, **cap)


def start(directory, index, harness, charge, check_drift=lambda: None):
    """Run a new P3Run in directory under the default cap, keeping its reports and what its pieces noted."""
    observed = new_observed()
    reports = []
    run = build_reporting_run(directory, index, harness, charge, observed, reports, check_drift)
    outcome = run.run()
    return SimpleNamespace(
        directory=directory, index=index, harness=harness, outcome=outcome, observed=observed, reports=reports
    )


def reopen(paused, charge, check_drift=lambda: None, **cap):
    """A new P3Run over the paused run's directory, as a second process would build it, noting into the same record."""
    return build_reporting_run(
        paused.directory, paused.index, paused.harness, charge, paused.observed, paused.reports, check_drift, **cap
    )


def fail_on_drift():
    """A drift check that fails, naming the text that moved and its cosine to the cached vector."""
    raise RunPaused("drift", "drift check", f"{MOVED_TEXT} moved: cosine {MOVED_COSINE} to its cached vector")


def drift_events(paused):
    """How many times the run's drift check ran."""
    return [what for what, _ in paused.observed.events].count("drift")


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    """Phase 0's harness over the kennels corpus, and the plan it grades a success."""
    return build_harness(tmp_path_factory.mktemp("pauses-corpus"))


@pytest.fixture
def cap_paused(tmp_path, kennels_index, harness):
    """A run whose logged spend reached USD 8.00 on the first slice's 128th call."""
    return start(tmp_path, kennels_index, harness, flat(CAP_TASK_COST))


@pytest.fixture
def drift_paused(tmp_path, kennels_index, harness):
    """A run whose drift check failed at the run start."""
    return start(tmp_path, kennels_index, harness, flat(TASK_COST), check_drift=fail_on_drift)


@pytest.fixture
def drift_paused_mid_screen(tmp_path, kennels_index, harness):
    """A run paused by the provider in the screen after 149 rows, whose resume then failed the drift check."""
    paused = start(tmp_path, kennels_index, harness, provider_down_at(150))
    paused.outcome = reopen(paused, flat(TASK_COST), check_drift=fail_on_drift).run()
    return paused


def joined(reports):
    """Everything the run reported, as one text."""
    return "\n".join(reports)


def test_cap_pause_reports_the_stage_it_paused_in(cap_paused):
    assert "first slice" in joined(cap_paused.reports)


def test_cap_pause_reports_the_spend_so_far(cap_paused):
    assert SPENT_AT_THE_CAP.search(joined(cap_paused.reports)) is not None


def test_cap_pause_reports_the_projection_for_what_is_left(cap_paused):
    numbers = [float(number) for number in NUMBER.findall(joined(cap_paused.reports))]
    assert any(number == pytest.approx(LEFT_AT_THE_CAP, abs=0.005) for number in numbers)


def test_cap_pause_resumed_under_a_raised_cap_pauses_again_at_the_raised_cap(cap_paused):
    outcome = reopen(cap_paused, flat(CAP_TASK_COST), cap=8.5).run()
    assert (outcome.state, outcome.reason, len(read_cost_rows(cap_paused.directory))) == ("paused", "cap", 136)


def test_cap_pause_resumed_under_a_raised_cap_records_the_raised_cap_in_the_manifest(cap_paused):
    reopen(cap_paused, flat(CAP_TASK_COST), cap=70.0).run()
    assert read_manifest(cap_paused.directory).cap_usd == pytest.approx(70.0)


def test_cap_pause_ended_marks_the_run_stopped(cap_paused):
    assert reopen(cap_paused, flat(CAP_TASK_COST)).end().state == "stopped"


def test_cap_pause_ended_keeps_every_row(cap_paused):
    reopen(cap_paused, flat(CAP_TASK_COST)).end()
    assert len(read_rows(cap_paused.directory)) == 128


def test_cap_pause_ended_sends_no_call(cap_paused):
    reopen(cap_paused, flat(CAP_TASK_COST)).end()
    assert len(read_cost_rows(cap_paused.directory)) == 128


def test_cap_pause_ended_leaves_no_decision(cap_paused):
    reopen(cap_paused, flat(CAP_TASK_COST)).end()
    decisions = [(cap_paused.directory / name).exists() for name in (SCREEN_DECISION, CONVERGE_DECISION)]
    assert decisions == [False, False]


def test_drift_pause_reports_the_text_that_moved(drift_paused):
    assert MOVED_TEXT in joined(drift_paused.reports)


def test_drift_pause_reports_by_how_much_it_moved(drift_paused):
    assert MOVED_COSINE in joined(drift_paused.reports)


def test_drift_pause_resumed_with_vectors_that_no_longer_move_is_refused(drift_paused):
    with pytest.raises(RunStartFailed):
        reopen(drift_paused, flat(TASK_COST)).run()


def test_refused_drift_resume_runs_no_new_drift_check(drift_paused):
    with pytest.raises(RunStartFailed):
        reopen(drift_paused, flat(TASK_COST)).run()
    assert drift_events(drift_paused) == 1


def test_refused_drift_resume_sends_no_call(drift_paused):
    with pytest.raises(RunStartFailed):
        reopen(drift_paused, flat(TASK_COST)).run()
    assert read_cost_rows(drift_paused.directory) == []


def test_drift_check_failed_at_a_resume_pauses_on_drift(drift_paused_mid_screen):
    outcome = drift_paused_mid_screen.outcome
    assert (outcome.state, outcome.reason) == ("paused", "drift")


def test_drift_pause_ended_marks_the_run_stopped(drift_paused_mid_screen):
    assert reopen(drift_paused_mid_screen, flat(TASK_COST)).end().state == "stopped"


def test_drift_pause_ended_keeps_every_row(drift_paused_mid_screen):
    reopen(drift_paused_mid_screen, flat(TASK_COST)).end()
    assert len(read_rows(drift_paused_mid_screen.directory)) == 149


def test_drift_pause_ended_never_re_embeds(drift_paused_mid_screen):
    # One drift check at the start, one at the resume that failed, none at the end.
    reopen(drift_paused_mid_screen, flat(TASK_COST)).end()
    assert drift_events(drift_paused_mid_screen) == 2


def test_drift_pause_ended_sends_no_call(drift_paused_mid_screen):
    reopen(drift_paused_mid_screen, flat(TASK_COST)).end()
    assert len(read_cost_rows(drift_paused_mid_screen.directory)) == 149


def test_drift_pause_ended_leaves_no_decision(drift_paused_mid_screen):
    reopen(drift_paused_mid_screen, flat(TASK_COST)).end()
    directory = drift_paused_mid_screen.directory
    assert [(directory / name).exists() for name in (SCREEN_DECISION, CONVERGE_DECISION)] == [False, False]


# Above the fixture cap (USD 8.00) and apart from the run's default at a first start (USD 8.50); reached at call 132.
RAISED_CAP = 8.25
# Above the first cap (USD 8.00) and not above the raised one in force (USD 8.25).
BETWEEN_THE_CAPS = 8.125


def cut_final_row_short(directory):
    """The rows file as an interrupt mid-append leaves it: its final line cut halfway, with no line end."""
    path = directory / ROWS
    lines = path.read_text(encoding="utf-8").splitlines()
    last = lines[-1]
    path.write_text("\n".join(lines[:-1]) + "\n" + last[: len(last) // 2], encoding="utf-8")
    return path


def slot_keys(rows):
    """Each row's cell, model and task."""
    return {(row.agent.cell, row.agent.model, row.agent.task) for row in rows}


@pytest.fixture
def raised_then_provider_paused(cap_paused):
    """The cap pause resumed under USD 8.25, paused again by the pinned provider down at its 4th sent call."""
    cap_paused.second = reopen(cap_paused, provider_down_at(4, CAP_TASK_COST), cap=RAISED_CAP).run()
    return cap_paused


def test_load_rows_drops_a_final_line_cut_short(cap_paused):
    rows = load_rows(cut_final_row_short(cap_paused.directory))
    assert len(rows) == 127


def test_load_rows_rewrites_the_file_without_the_cut_line(cap_paused):
    path = cut_final_row_short(cap_paused.directory)
    load_rows(path)
    assert (len(read_rows(cap_paused.directory)), path.read_text(encoding="utf-8").endswith("\n")) == (127, True)


def test_resume_after_a_row_cut_short_reaches_the_raised_cap_with_no_call_paid_twice(cap_paused):
    cut_final_row_short(cap_paused.directory)
    outcome = reopen(cap_paused, flat(CAP_TASK_COST), cap=RAISED_CAP).run()
    rows = read_rows(cap_paused.directory)
    observed = (outcome.state, outcome.reason, len(read_cost_rows(cap_paused.directory)), len(rows))
    assert (observed, len(slot_keys(rows))) == (("paused", "cap", 132, 132), 132)


def test_raised_cap_stands_when_a_later_pause_is_resumed_with_no_cap_given(raised_then_provider_paused):
    paused = raised_then_provider_paused
    outcome = reopen(paused, flat(CAP_TASK_COST)).run()
    assert (outcome.state, outcome.reason, len(read_cost_rows(paused.directory))) == ("paused", "cap", 132)


def test_first_start_with_no_cap_runs_under_the_gate_1_cap(tmp_path):
    # Gate 1 (spec Addendum 5, requirement 75): the hard cap is USD 8.50.
    assert cap_in_force(tmp_path, None) == pytest.approx(8.50)


def test_raised_cap_is_the_cap_in_force_after_a_later_pause(raised_then_provider_paused):
    assert cap_in_force(raised_then_provider_paused.directory, None) == pytest.approx(RAISED_CAP)


def test_explicit_cap_not_above_the_raised_cap_in_force_is_refused_at_a_cap_pause(cap_paused):
    reopen(cap_paused, flat(CAP_TASK_COST), cap=RAISED_CAP).run()
    with pytest.raises(RunStartFailed):
        reopen(cap_paused, flat(CAP_TASK_COST), cap=BETWEEN_THE_CAPS).run()
    assert len(read_cost_rows(cap_paused.directory)) == 132
