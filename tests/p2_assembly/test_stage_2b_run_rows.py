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
from stage_stub import ROWS_FILE, STANDING_USAGE, STATUS_FILE, TRANSIENT_BODY, count_repeated_bodies

from p2_assembly.factual_tasks import derive_task_id
from p2_assembly.plan_2b import ANCHOR
from p2_assembly.stage_2b import RunRefused, hash_plan, list_calls, read_rows, read_status

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

# Two tasks on three models, 7 rows each.
ROWS = 42


def test_stage_2b_writes_seven_rows_per_task_and_model_naming_what_served_and_what_it_answered(
    run_stage, build_stage_inputs, tmp_path
):
    plan = build_stage_inputs(0).plan
    expected = sorted([*((cell.label, False) for cell in plan.cells), (ANCHOR.label, True)])
    tasks = {derive_task_id(task) for task in [*plan.request_tasks, *plan.factual_tasks]}
    run_stage()
    rows = read_rows(tmp_path / "run")
    written = {
        key: sorted((row.cell, row.is_repeat) for row in rows if (row.task, row.model) == key)
        for key in {(row.task, row.model) for row in rows}
    }
    assert sorted(Counter((row.task, row.model) for row in rows).values()) == [7, 7, 7, 7, 7, 7]
    assert written == {(task, model): expected for task in tasks for model in REPLY_PROVIDER}
    assert {(row.model, row.served_model, row.provider) for row in rows} == {
        (DEEPSEEK, DEEPSEEK, "DeepInfra"),
        (GEMMA, GEMMA, "Novita"),
        (GPT_OSS, GPT_OSS, "Groq"),
    }
    assert [(row.content, row.finish_reason, row.usage) for row in rows] == [
        ("not json", "stop", STANDING_USAGE)
    ] * ROWS


def test_stage_2b_sends_each_text_once_and_the_anchor_twice_per_task_each_row_naming_its_own_call(
    run_stage, build_stage_inputs, openrouter_stub, tmp_path
):
    inputs = build_stage_inputs(0)
    listed = {call.id for call in list_calls(inputs.plan, inputs.inventory)}
    run_stage()
    rows = read_rows(tmp_path / "run")
    anchors = {(row.task, row.model): row.call for row in rows if row.cell == ANCHOR.label and not row.is_repeat}
    repeats = {(row.task, row.model): row.call for row in rows if row.is_repeat}
    calls = {model: len({row.call for row in rows if row.model == model}) for model in REPLY_PROVIDER}
    assert count_repeated_bodies(openrouter_stub, REPLY_PROVIDER) == {DEEPSEEK: [2, 2], GEMMA: [2, 2], GPT_OSS: [2, 2]}
    assert calls == Counter(body["model"] for body in openrouter_stub.read_chat_requests())
    assert {key: repeats[key] != call for key, call in anchors.items()} == {key: True for key in anchors}
    assert sorted({row.call for row in rows} - listed) == []


def test_stage_2b_ends_complete_writing_the_status_it_returns_with_the_plan_hash_and_a_one_minute_ceiling(
    run_stage, build_stage_inputs, tmp_path
):
    status = run_stage()
    assert read_status(tmp_path / "run") == status
    assert (status.state, status.plan_hash, status.ceiling_minutes) == (
        "complete",
        hash_plan(build_stage_inputs(0).plan),
        1,
    )


def test_rerun_of_a_complete_stage_is_refused_sending_nothing_and_leaving_the_status_as_it_was(
    run_stage, openrouter_stub, tmp_path
):
    run_stage()
    sent = len(openrouter_stub.read_chat_requests())
    written = (tmp_path / "run" / STATUS_FILE).read_bytes()
    with pytest.raises(RunRefused) as refused:
        run_stage()
    assert (refused.value.state, len(openrouter_stub.read_chat_requests())) == ("complete", sent)
    assert (tmp_path / "run" / STATUS_FILE).read_bytes() == written


def test_rerun_after_the_rows_are_lost_sends_no_request_and_marks_every_row_from_cache(
    run_stage, openrouter_stub, tmp_path
):
    run_stage()
    sent = len(openrouter_stub.read_chat_requests())
    (tmp_path / "run" / ROWS_FILE).unlink()
    (tmp_path / "run" / STATUS_FILE).unlink()
    run_stage()
    assert len(openrouter_stub.read_chat_requests()) == sent
    assert [row.from_cache for row in read_rows(tmp_path / "run")] == [True] * ROWS


def test_rerun_under_another_plan_is_refused(run_stage, openrouter_stub, build_stage_inputs):
    other = build_stage_inputs(1)
    # gpt-oss-20b answers 503 to every attempt, so the first run pauses: only a paused run would otherwise resume.
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    run_stage()
    with pytest.raises(RunRefused):
        run_stage(other)
