"""How stage 2b pauses, resumes and stops on what a provider answers (.spec/p2-assembly-card.md, Failure 39, Addendum 1
requirement 45, Addendum 2 requirements 52 and 53; Technical constraints: the USD 3.00 hard cap, and routing that names
one endpoint per model with no provider change during a run).

Requirement 53: a status that is not retried (408, 409, 425, 429 and 5xx are) fails the call at once and stops the run.
Given a pinned call answered 404, no second request is sent and the run stops, naming the status and the call; the
failed call is never scored as a miss, so it has no row.

Requirement 39: a call that uses all 8 attempts pauses the run, which never switches provider. Requirement 45: a pause is
a clean stop that records which stage and call it reached and is marked paused, not stopped (requirement 46: a paused
run is not stalled). The ceiling's sample (requirement 64) runs before any other call and sends every model, so the first
call to a model that never answers is in the sample. Rerunning the same command resumes the run: calls already in the
response cache are not sent again and cost nothing, so the logged cost rises only by the new calls, and every row is
written once. The resumed run sends no cached call again, so per healthy model each request body still reached the
provider once over both runs, except each task's anchor, sent once for the anchor and once for its repeat.

A run's status names the call it reached as "<model> <call id>", since a call id repeats across the three models. Only a
paused run resumes: a rerun over a stopped run is refused with RunRefused before anything is sent.

A reply that names a provider other than the pin's stops the run, and a run whose logged cost has already reached the
cap stops before it sends anything.

Requirements 36 and 37: stage 2b starts only after both gates have passed. run_stage_2b raises GateError, before any row,
when a gate's record is missing or records that it did not pass; each gate writes its record as the file gates.DRY_RUN or
gates.BRIDGE_CHECK names in the directory the run is given (write_gate_records, tests/p2_assembly/stage_stub.py). A
refused run writes no measured_rows.jsonl and sends nothing, the ceiling's sample included. What each gate records is
in tests/p2_assembly/test_gate_records.py.

The plan is the two-task plan (build_stage_inputs), run by run_stage against the provider stub on 127.0.0.1, each model
answered by its pinned provider unless a test says otherwise; refuse_off_loopback refuses any other connection. The cost
log (read_logged_costs, tests/conftest.py) writes each cost with 8 decimals (jsonrag_eval.spend), so a cost is compared
as it reads back at that precision.
"""

import json
from collections import Counter

import pytest
from gate_stub import DEEPSEEK, GEMMA, GPT_OSS, REPLY_PROVIDER, answer_every_pinned_model
from stage_stub import NOT_FOUND_BODY, ROWS_FILE, TRANSIENT_BODY, count_repeated_bodies

from p2_assembly.gates import BRIDGE_CHECK, DRY_RUN, GateError
from p2_assembly.stage_2b import CEILING_STAGE, RunRefused, list_calls, read_rows, read_status

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

REPLY_COST = 2.0**-10
# The cost log writes 8 decimals, so REPLY_COST (0.0009765625) reads back as this (0.00097656).
LOGGED_REPLY_COST = round(REPLY_COST, 8)
# Requirement 39: a call that fails on every attempt makes 8 of them.
ATTEMPTS = 8
# Two tasks on three models, 7 rows each.
ROWS = 42


# Each gate absent or not passed in turn; both absent is the third partition of each.
GATES_NOT_PASSED = [
    pytest.param({}, id="no-gate-record"),
    pytest.param({DRY_RUN: False, BRIDGE_CHECK: True}, id="dry-run-not-passed"),
    pytest.param({DRY_RUN: True, BRIDGE_CHECK: False}, id="bridge-check-not-passed"),
]


@pytest.fixture
def pause_then_resume(run_stage, openrouter_stub):
    """Run the stage with every reply costing REPLY_COST and gpt-oss-20b answering 503 to every attempt, so the run
    pauses; then let gpt-oss-20b answer again and rerun. Returns the resumed run's status."""
    answer_every_pinned_model(openrouter_stub, cost=REPLY_COST)
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    run_stage()
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], cost=REPLY_COST)
    return run_stage()


def test_stage_2b_stops_on_a_reply_from_another_provider(run_stage, openrouter_stub, tmp_path):
    openrouter_stub.answer_model(GEMMA, provider="Together")
    status = run_stage()
    rows = read_rows(tmp_path / "run")
    assert (status.state, sorted({row.provider for row in rows} - set(REPLY_PROVIDER.values()))) == ("stopped", [])


def test_stage_2b_stops_before_any_request_at_the_spend_cap(run_stage, openrouter_stub, build_spent_cost_log, tmp_path):
    cost_log = build_spent_cost_log(tmp_path / "costs.tsv", 3.0)
    status = run_stage(cost_log=cost_log)
    assert (status.state, openrouter_stub.read_chat_requests()) == ("stopped", [])


@pytest.mark.parametrize("gates", GATES_NOT_PASSED)
def test_stage_2b_refuses_to_start_without_both_gates_passed_writing_no_row_and_sending_nothing(
    gates, run_stage, openrouter_stub, tmp_path
):
    with pytest.raises(GateError):
        run_stage(gates=gates)
    assert ((tmp_path / "run" / ROWS_FILE).exists(), openrouter_stub.read_chat_requests()) == (False, [])


def test_stage_2b_stops_on_a_404_at_once_naming_the_status_and_the_call_and_scoring_no_row(
    run_stage, openrouter_stub, build_stage_inputs, tmp_path
):
    inputs = build_stage_inputs(0)
    listed = {f"{GPT_OSS} {call.id}" for call in list_calls(inputs.plan, inputs.inventory)}
    openrouter_stub.refuse_model(GPT_OSS, 404, NOT_FOUND_BODY)
    status = run_stage()
    requests = openrouter_stub.read_chat_requests()
    assert (Counter(body["model"] for body in requests)[GPT_OSS], requests[-1]["model"]) == (1, GPT_OSS)
    assert (status.state, "404" in status.reason, status.call in listed) == ("stopped", True, True)
    assert [row for row in read_rows(tmp_path / "run") if row.model == GPT_OSS] == []
    with pytest.raises(RunRefused) as refused:
        run_stage()
    assert (refused.value.state, len(openrouter_stub.read_chat_requests())) == ("stopped", len(requests))


def test_stage_2b_pauses_after_eight_attempts_at_one_provider_recording_the_stage_and_call_it_reached(
    run_stage, openrouter_stub, build_stage_inputs
):
    inputs = build_stage_inputs(0)
    listed = {f"{GPT_OSS} {call.id}" for call in list_calls(inputs.plan, inputs.inventory)}
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    status = run_stage()
    routed = [
        json.dumps(body["provider"], sort_keys=True)
        for body in openrouter_stub.read_chat_requests()
        if body["model"] == GPT_OSS
    ]
    assert list(Counter(routed).values()) == [ATTEMPTS]
    assert (status.state, status.stage, status.call in listed) == ("paused", CEILING_STAGE, True)


def test_resumed_stage_2b_completes_without_resending_cached_calls_or_rewriting_rows(
    pause_then_resume, openrouter_stub, read_logged_costs, tmp_path
):
    written = Counter((row.task, row.cell, row.is_repeat, row.model) for row in read_rows(tmp_path / "run"))
    assert pause_then_resume.state == "complete"
    assert count_repeated_bodies(openrouter_stub, (DEEPSEEK, GEMMA)) == {DEEPSEEK: [2, 2], GEMMA: [2, 2]}
    assert sorted(written.values()) == [1] * ROWS
    # Every request but the eight failed attempts was answered, at REPLY_COST each; nothing answered from the cache
    # is logged.
    answered = len(openrouter_stub.read_chat_requests()) - ATTEMPTS
    assert read_logged_costs(tmp_path / "costs.tsv") == pytest.approx([LOGGED_REPLY_COST] * answered)


def test_resumed_stage_2b_rewrites_a_rows_file_whose_last_write_was_cut_short(run_stage, openrouter_stub, tmp_path):
    path = tmp_path / "run" / ROWS_FILE
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    run_stage()
    path.write_bytes(path.read_bytes()[:-10])
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS])
    assert run_stage().state == "complete"
    written = Counter((row.task, row.cell, row.is_repeat, row.model) for row in read_rows(tmp_path / "run"))
    assert (sorted(written.values()), path.read_text().endswith("\n")) == ([1] * ROWS, True)


def test_stage_2b_records_an_unexpected_error_as_a_stopped_run_and_raises_it_again(run_stage, monkeypatch, tmp_path):
    def fail(self, calls):
        raise ZeroDivisionError("a bug in the harness")

    monkeypatch.setattr("p2_assembly.stage_2b._Stage.send_calls", fail)
    with pytest.raises(ZeroDivisionError):
        run_stage()
    status = read_status(tmp_path / "run")
    assert (status.state, status.reason) == ("stopped", "ZeroDivisionError: a bug in the harness")
