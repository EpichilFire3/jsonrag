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

The plan is the two-task plan (build_stage_inputs), run by run_stage against the provider stub on 127.0.0.1, each model
answered by its pinned provider unless a test says otherwise; refuse_off_loopback refuses any other connection. The cost
log (read_logged_costs, tests/conftest.py) writes each cost with 8 decimals (jsonrag_eval.spend), so a cost is compared
as it reads back at that precision.
"""

import json
from collections import Counter

import pytest
from gate_stub import DEEPSEEK, GEMMA, GPT_OSS, REPLY_PROVIDER, answer_every_pinned_model
from stage_stub import NOT_FOUND_BODY, TRANSIENT_BODY, count_repeated_bodies

from p2_assembly.stage_2b import CEILING_STAGE, RunRefused, list_calls, read_rows

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

REPLY_COST = 2.0**-10
# The cost log writes 8 decimals, so REPLY_COST (0.0009765625) reads back as this (0.00097656).
LOGGED_REPLY_COST = round(REPLY_COST, 8)
# Requirement 39: a call that fails on every attempt makes 8 of them.
ATTEMPTS = 8
# Two tasks on three models, 7 rows each.
ROWS = 42


@pytest.fixture
def pause_then_resume(run_stage, openrouter_stub):
    """Run the stage with every reply costing REPLY_COST and gpt-oss-20b answering 503 to every attempt, so the run
    pauses; then let gpt-oss-20b answer again and rerun. Returns the resumed run's status."""
    answer_every_pinned_model(openrouter_stub, cost=REPLY_COST)
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    run_stage()
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], cost=REPLY_COST)
    return run_stage()


def test_stage_2b_sends_no_second_request_after_a_404(run_stage, openrouter_stub):
    openrouter_stub.refuse_model(GPT_OSS, 404, NOT_FOUND_BODY)
    run_stage()
    requests = openrouter_stub.read_chat_requests()
    assert (Counter(body["model"] for body in requests)[GPT_OSS], requests[-1]["model"]) == (1, GPT_OSS)


def test_stage_2b_stops_on_a_404_naming_the_status(run_stage, openrouter_stub):
    openrouter_stub.refuse_model(GPT_OSS, 404, NOT_FOUND_BODY)
    status = run_stage()
    assert (status.state, "404" in status.reason) == ("stopped", True)


def test_stage_2b_stopped_by_a_404_names_the_call(run_stage, openrouter_stub, build_stage_inputs):
    inputs = build_stage_inputs(0)
    listed = {f"{GPT_OSS} {call.id}" for call in list_calls(inputs.plan, inputs.inventory)}
    openrouter_stub.refuse_model(GPT_OSS, 404, NOT_FOUND_BODY)
    status = run_stage()
    assert status.call in listed


def test_stage_2b_scores_no_row_for_a_call_answered_404(run_stage, openrouter_stub, tmp_path):
    openrouter_stub.refuse_model(GPT_OSS, 404, NOT_FOUND_BODY)
    run_stage()
    rows = read_rows(tmp_path / "run")
    assert [row for row in rows if row.model == GPT_OSS] == []


def test_stage_2b_pauses_after_eight_attempts_at_one_provider(run_stage, openrouter_stub):
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    run_stage()
    routed = [
        json.dumps(body["provider"], sort_keys=True)
        for body in openrouter_stub.read_chat_requests()
        if body["model"] == GPT_OSS
    ]
    assert list(Counter(routed).values()) == [ATTEMPTS]


def test_paused_stage_2b_records_the_stage_it_reached(run_stage, openrouter_stub):
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    status = run_stage()
    assert (status.state, status.stage) == ("paused", CEILING_STAGE)


def test_paused_stage_2b_names_the_call_it_reached(run_stage, openrouter_stub, build_stage_inputs):
    inputs = build_stage_inputs(0)
    listed = {f"{GPT_OSS} {call.id}" for call in list_calls(inputs.plan, inputs.inventory)}
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    status = run_stage()
    assert status.call in listed


def test_resumed_stage_2b_sends_no_cached_call_again(pause_then_resume, openrouter_stub):
    assert count_repeated_bodies(openrouter_stub, (DEEPSEEK, GEMMA)) == {DEEPSEEK: [2, 2], GEMMA: [2, 2]}


def test_resumed_stage_2b_writes_each_row_once(pause_then_resume, tmp_path):
    rows = read_rows(tmp_path / "run")
    written = Counter((row.task, row.cell, row.is_repeat, row.model) for row in rows)
    assert sorted(written.values()) == [1] * ROWS


def test_resumed_stage_2b_ends_complete(pause_then_resume):
    assert pause_then_resume.state == "complete"


def test_resumed_stage_2b_logs_cost_only_for_calls_sent(
    pause_then_resume, openrouter_stub, read_logged_costs, tmp_path
):
    # Every request but the eight failed attempts was answered, at REPLY_COST each; nothing answered from the cache
    # is logged.
    answered = len(openrouter_stub.read_chat_requests()) - ATTEMPTS
    assert read_logged_costs(tmp_path / "costs.tsv") == pytest.approx([LOGGED_REPLY_COST] * answered)


def test_rerun_of_a_stopped_stage_is_refused_and_sends_nothing(run_stage, openrouter_stub):
    openrouter_stub.refuse_model(GPT_OSS, 404, NOT_FOUND_BODY)
    run_stage()
    sent = len(openrouter_stub.read_chat_requests())
    with pytest.raises(RunRefused) as refused:
        run_stage()
    assert (refused.value.state, len(openrouter_stub.read_chat_requests())) == ("stopped", sent)


def test_stage_2b_stops_on_a_reply_from_another_provider(run_stage, openrouter_stub, tmp_path):
    openrouter_stub.answer_model(GEMMA, provider="Together")
    status = run_stage()
    rows = read_rows(tmp_path / "run")
    assert (status.state, sorted({row.provider for row in rows} - set(REPLY_PROVIDER.values()))) == ("stopped", [])


def test_stage_2b_stops_before_any_request_at_the_spend_cap(run_stage, openrouter_stub, build_spent_cost_log, tmp_path):
    cost_log = build_spent_cost_log(tmp_path / "costs.tsv", 3.0)
    status = run_stage(cost_log=cost_log)
    assert (status.state, openrouter_stub.read_chat_requests()) == ("stopped", [])
