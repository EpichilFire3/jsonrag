"""Stage 2b's run loop and the rows it writes (.spec/p2-assembly-card.md, Behaviour 17, Addendum 2 requirement 52,
Addendum 5 requirement 64, Addendum 8 requirement 70; Technical constraints: each stage writes its results when it ends,
and every paid call names its model and provider).

Each task of the frozen plan goes through every cell on every pinned model, and repeats the anchor for the A/A noise
floor: 7 rows per task per model, six cells and the repeat, which carries the anchor's label and is_repeat. No replay
pass runs. When two cells send byte-identical text for the same task and model, one call serves both rows
(requirement 70); the repeat is always its own call, stored and looked up under a key of its own, and its tag is never
sent (requirement 52), so per model each distinct request body reaches the provider once, except the anchor's, which
reaches it twice per task: once for the anchor and once, identical, for the repeat. The ceiling's sample (requirement
64) puts its replies in the response cache, so the rest of the stage does not send them again. A row names the model it
was asked of, the model and provider that served it, the call that served it, and the reply's content, finish reason and
usage.

The run ends complete, writes the status it returns, and records the plan's hash and the ceiling. On loopback every call
takes far under a second and the two-task plan sends fewer than 60 calls, so 120% of the extrapolated time, rounded up
to the whole minute, is 1 minute. Only a paused run resumes (requirement 45); a rerun over a complete run is refused
with RunRefused before anything is written, so it sends nothing and leaves run_status.json as it was. Rulings, not
spec, tested as the code's documented contract: a call cached without rows is answered from the cache with from_cache
true (a run whose rows and status are gone starts anew, and requirement 52's own key answers its repeat), and a rerun
of a paused run under a different plan hash is refused with RunRefused.

The plan is the two-task plan (build_stage_inputs, tests/p2_assembly/conftest.py), run by run_stage against the provider
stub standing in for OpenRouter on 127.0.0.1: each pinned model answered by its pinned provider with "not json", 12
prompt tokens, 3 output tokens and no cost. refuse_off_loopback refuses any other connection.
"""

from collections import Counter

import pytest
from gate_stub import DEEPSEEK, GEMMA, GPT_OSS, REPLY_PROVIDER
from stage_stub import ROWS_FILE, STATUS_FILE, TRANSIENT_BODY, count_repeated_bodies

from jsonrag_eval.pinned import Usage
from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.plan_2b import ANCHOR
from p2_assembly.stage_2b import RunRefused, hash_plan, list_calls, read_rows, read_status

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

# Two tasks on three models, 7 rows each.
ROWS = 42
STANDING_USAGE = Usage(prompt_tokens=12, output_tokens=3, reasoning_tokens=None, cost=0.0)


def test_stage_2b_writes_seven_rows_per_task_and_model(run_stage, tmp_path):
    run_stage()
    rows = read_rows(tmp_path / "run")
    assert sorted(Counter((row.task, row.model) for row in rows).values()) == [7, 7, 7, 7, 7, 7]


def test_stage_2b_rows_cover_every_cell_and_the_anchor_repeat(run_stage, build_stage_inputs, tmp_path):
    plan = build_stage_inputs(0).plan
    expected = sorted([*((cell.label, False) for cell in plan.cells), (ANCHOR.label, True)])
    tasks = {derive_task_id(task) for task in [*plan.request_tasks, *plan.factual_tasks]}
    run_stage()
    rows = read_rows(tmp_path / "run")
    written = {
        key: sorted((row.cell, row.is_repeat) for row in rows if (row.task, row.model) == key)
        for key in {(row.task, row.model) for row in rows}
    }
    assert written == {(task, model): expected for task in tasks for model in REPLY_PROVIDER}


def test_stage_2b_rows_name_the_model_and_provider_that_served_them(run_stage, tmp_path):
    run_stage()
    rows = read_rows(tmp_path / "run")
    assert {(row.model, row.served_model, row.provider) for row in rows} == {
        (DEEPSEEK, DEEPSEEK, "DeepInfra"),
        (GEMMA, GEMMA, "Novita"),
        (GPT_OSS, GPT_OSS, "Groq"),
    }


def test_stage_2b_rows_keep_the_reply_and_its_usage(run_stage, tmp_path):
    run_stage()
    rows = read_rows(tmp_path / "run")
    replies = [(row.content, row.finish_reason, row.usage) for row in rows]
    assert replies == [("not json", "stop", STANDING_USAGE)] * ROWS


def test_stage_2b_sends_each_text_once_and_the_anchor_twice_per_task(run_stage, openrouter_stub):
    run_stage()
    assert count_repeated_bodies(openrouter_stub, REPLY_PROVIDER) == {DEEPSEEK: [2, 2], GEMMA: [2, 2], GPT_OSS: [2, 2]}


def test_stage_2b_rows_name_one_call_per_request_sent(run_stage, openrouter_stub, tmp_path):
    run_stage()
    rows = read_rows(tmp_path / "run")
    calls = {model: len({row.call for row in rows if row.model == model}) for model in REPLY_PROVIDER}
    assert calls == Counter(body["model"] for body in openrouter_stub.read_chat_requests())


def test_stage_2b_repeat_row_is_served_by_a_call_of_its_own(run_stage, tmp_path):
    run_stage()
    rows = read_rows(tmp_path / "run")
    anchors = {(row.task, row.model): row.call for row in rows if row.cell == ANCHOR.label and not row.is_repeat}
    repeats = {(row.task, row.model): row.call for row in rows if row.is_repeat}
    assert {key: repeats[key] != call for key, call in anchors.items()} == {key: True for key in anchors}


def test_stage_2b_rows_name_calls_the_stage_lists(run_stage, build_stage_inputs, tmp_path):
    inputs = build_stage_inputs(0)
    listed = {call.id for call in list_calls(inputs.plan, inputs.inventory)}
    run_stage()
    rows = read_rows(tmp_path / "run")
    assert sorted({row.call for row in rows} - listed) == []


def test_stage_2b_ends_complete(run_stage):
    status = run_stage()
    assert status.state == "complete"


def test_stage_2b_writes_the_status_it_returns(run_stage, tmp_path):
    status = run_stage()
    assert read_status(tmp_path / "run") == status


def test_stage_2b_records_the_plan_hash(run_stage, build_stage_inputs):
    status = run_stage()
    assert status.plan_hash == hash_plan(build_stage_inputs(0).plan)


def test_stage_2b_records_a_one_minute_ceiling_on_loopback(run_stage):
    status = run_stage()
    assert status.ceiling_minutes == 1


def test_rerun_of_a_complete_stage_sends_no_request(run_stage, openrouter_stub):
    run_stage()
    sent = len(openrouter_stub.read_chat_requests())
    with pytest.raises(RunRefused) as refused:
        run_stage()
    assert (refused.value.state, len(openrouter_stub.read_chat_requests())) == ("complete", sent)


def test_refused_rerun_leaves_the_run_status_unchanged(run_stage, tmp_path):
    run_stage()
    written = (tmp_path / "run" / STATUS_FILE).read_bytes()
    with pytest.raises(RunRefused):
        run_stage()
    assert (tmp_path / "run" / STATUS_FILE).read_bytes() == written


def test_rerun_after_the_rows_are_lost_sends_no_request(run_stage, openrouter_stub, tmp_path):
    run_stage()
    sent = len(openrouter_stub.read_chat_requests())
    (tmp_path / "run" / ROWS_FILE).unlink()
    (tmp_path / "run" / STATUS_FILE).unlink()
    run_stage()
    assert len(openrouter_stub.read_chat_requests()) == sent


def test_rerun_after_the_rows_are_lost_marks_rows_from_cache(run_stage, tmp_path):
    run_stage()
    (tmp_path / "run" / ROWS_FILE).unlink()
    (tmp_path / "run" / STATUS_FILE).unlink()
    run_stage()
    rows = read_rows(tmp_path / "run")
    assert [row.from_cache for row in rows] == [True] * ROWS


def test_rerun_under_another_plan_is_refused(run_stage, openrouter_stub, build_stage_inputs):
    other = build_stage_inputs(1)
    # gpt-oss-20b answers 503 to every attempt, so the first run pauses: only a paused run would otherwise resume.
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    run_stage()
    with pytest.raises(RunRefused):
        run_stage(other)
