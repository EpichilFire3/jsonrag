"""The no-spend preflight (.spec/p2-assembly-card.md, Technical constraints, Addendum 4 requirement 56, Addendum 5
requirements 63 and 64; ticket #65 criterion 4, implementer ruling D7).

A no-spend preflight runs every per-operation step of both stages on the corpus's worst-case inputs before the recorded
run, and makes no paid call. It runs the stage 2a estimator over every step stage 2a runs and writes the ceiling record:
the estimate, the ceiling, the steps timed, the sample and the commit it ran at. Stage 2a runs four steps: "tables",
"field-reachability", the list index build and list cost (the last two named by the ceiling module's LIST_INDEX_STEP
and LIST_COST_STEP, which the spec does not name). Stage 2b's per-operation steps that make no call are "render",
"prompts and tokens" and "phase 0 grader"; each step time names its stage, "2a" or "2b". Stage 2b's sample of
requirement 64 runs inside the recorded run, not here, so the preflight sends nothing. Its own record, in the directory
it is given, counts its paid calls and carries the factual prompt's hash.

The preflight runs with Hugging Face offline (HF_HUB_OFFLINE and TRANSFORMERS_OFFLINE set to 1 for its length and
restored after), so the tokenizers' own downloader cannot reach the network. Its phase 0 grader step seeds Python's
global random for phase 0's selftest and restores the state after.

The preflight runs once for the module, on the hand plan of tests/p2_assembly/conftest.py (hand_plan, written as JSON)
over the pets corpus, with stage 2a restricted to the pets document and phase 0's own harness read over that corpus:
what the real corpus's worst-case inputs cost is for the recorded run to show. The one check it skips is phase 0's own
prompts counting as phase 0 recorded them (check_input_tokens), which reads the 40 real tasks' documents. It counts tokens
under the harness's model_counter (cheap_preflight), which counts every text as a fixed number under each model's
tokenizer, so no model is loaded and no count is read. Every IPv4 and IPv6 connection Python opens during the preflight is refused and noted by the shared guard
(refuse_connections, tests/conftest.py), loopback included, so a paid call, a price read or a credit read fails the run
and shows in the notes. Both Hugging Face variables are unset before it runs, and Python's global random is seeded with a
probe value, so what the preflight leaves behind can be compared with what it found.

Ruling D7: the preflight fails any request that leaves the machine. refuse_off_machine is that guard; its refusal is
checked against documentation addresses (192.0.2.1, 2001:db8::1), so a guard that let the connection through would
send one packet to an address no host answers, never to OpenRouter or Groq, and fail on a socket error or the two-second
timeout. A step that meets the guard raises its OffMachineRequest unchanged, not as a PreflightFailed.
"""

import json
import os
import random
import re
import socket
import subprocess
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from p2_assembly.ceiling import LIST_COST_STEP, LIST_INDEX_STEP, EstimatorStopped, read_ceiling
from p2_assembly.gates import read_gate_record
from p2_assembly.preflight import (
    OffMachineRequest,
    PreflightFailed,
    PreflightRecord,
    refuse_hub_downloads,
    refuse_off_machine,
    run_bounded,
    run_preflight,
    run_stage_2b_worst_case,
    unmeasured_ceiling,
)
from p2_assembly.plan_2b import HarnessBugError
from p2_assembly.prompts import hash_factual_prompt

CHECKOUT = Path(__file__).resolve().parents[2]
SMALL_W_GURU = "guru-pets.json"
STAGE_2A_STEPS = {"tables", "field-reachability", LIST_INDEX_STEP, LIST_COST_STEP}
STAGE_2B_STEPS = {"render", "prompts and tokens", "phase 0 grader"}
HUB_OFFLINE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
RANDOM_PROBE = 4242

OFF_MACHINE = [
    pytest.param(socket.AF_INET, "192.0.2.1", id="ipv4-documentation-address"),
    pytest.param(socket.AF_INET6, "2001:db8::1", id="ipv6-documentation-address"),
]

HUB_SETTINGS_FOUND = [
    pytest.param({}, id="both-unset"),
    pytest.param({"HF_HUB_OFFLINE": "0", "TRANSFORMERS_OFFLINE": "0"}, id="both-set-online"),
    pytest.param({"HF_HUB_OFFLINE": "0"}, id="one-set-online-one-unset"),
]

HUB_SETTINGS_RESTORED = [
    pytest.param({}, {"HF_HUB_OFFLINE": None, "TRANSFORMERS_OFFLINE": None}, id="both-unset"),
    pytest.param(
        {"HF_HUB_OFFLINE": "0", "TRANSFORMERS_OFFLINE": "0"},
        {"HF_HUB_OFFLINE": "0", "TRANSFORMERS_OFFLINE": "0"},
        id="both-set-online",
    ),
    pytest.param(
        {"HF_HUB_OFFLINE": "0"},
        {"HF_HUB_OFFLINE": "0", "TRANSFORMERS_OFFLINE": None},
        id="one-set-online-one-unset",
    ),
]


def run_guarded_preflight(corpus, plan, tmp_path_factory, refuse_connections):
    """The preflight run over the hand plan and the pets document with every connection refused, both Hugging Face
    variables unset and Python's global random seeded with RANDOM_PROBE."""
    root = tmp_path_factory.mktemp("preflight")
    directory = root / "preflight"
    directory.mkdir()
    ceiling = root / "ceiling.json"
    plan_path = root / "plan_2b.json"
    plan_path.write_text(json.dumps(asdict(plan)), encoding="utf-8")
    reported = []
    original_random = random.getstate()
    try:
        with pytest.MonkeyPatch.context() as patch:
            attempts = refuse_connections(patch)
            for name in HUB_OFFLINE:
                patch.delenv(name, raising=False)
            random.seed(RANDOM_PROBE)
            random_before = random.getstate()
            times = run_preflight(
                plan_path,
                directory,
                ceiling,
                corpus=corpus,
                documents=[SMALL_W_GURU],
                report=reported.append,
            )
            random_after = random.getstate()
            hub_after = {name: os.environ.get(name) for name in HUB_OFFLINE}
    finally:
        random.setstate(original_random)
    return SimpleNamespace(
        times=times,
        attempts=attempts,
        directory=directory,
        ceiling=ceiling,
        random_before=random_before,
        random_after=random_after,
        hub_after=hub_after,
    )


@pytest.fixture(scope="module")
def preflight(pets_corpus, hand_plan, cheap_preflight, tmp_path_factory, refuse_connections):
    """The preflight run once over the hand plan and the pets document with every connection refused, both Hugging Face
    variables unset and Python's global random seeded with RANDOM_PROBE: the step times it returns, the connections it
    attempted, its directory and the path of the ceiling record it wrote, and the Hugging Face variables and global
    random state before and after it ran. cheap_preflight loads no tokenizer and no model: no count and no ranking is
    read here."""
    return run_guarded_preflight(pets_corpus, hand_plan, tmp_path_factory, refuse_connections)


@pytest.fixture(scope="module")
def preflight_records(preflight, list_record_files):
    """The records the preflight wrote in its directory, read as preflight records."""
    return [read_gate_record(PreflightRecord, path) for path in list_record_files(preflight.directory)]


def test_preflight_times_every_step_stage_2a_runs(preflight):
    timed = {time.step for time in preflight.times if time.stage == "2a"}
    assert sorted(STAGE_2A_STEPS - timed) == []


def test_preflight_times_every_per_operation_step_stage_2b_runs(preflight):
    timed = {time.step for time in preflight.times if time.stage == "2b"}
    assert sorted(STAGE_2B_STEPS - timed) == []


def test_preflight_times_only_the_two_stages(preflight):
    assert sorted({time.stage for time in preflight.times}) == ["2a", "2b"]


def test_preflight_opens_no_network_connection(preflight):
    assert preflight.attempts == []


def test_preflight_records_that_it_made_no_paid_call(preflight_records):
    assert [record.paid_calls for record in preflight_records] == [0]


def test_preflight_records_that_it_passed(preflight_records):
    assert [record.has_passed for record in preflight_records] == [True]


def test_preflight_records_the_factual_prompts_hash(preflight_records):
    assert [record.prompts for record in preflight_records] == [{"factual": hash_factual_prompt()}]


def test_preflight_writes_a_ceiling_record_that_timed_every_stage_2a_step(preflight):
    record = read_ceiling(preflight.ceiling, required=())
    assert sorted(record.steps) == sorted(STAGE_2A_STEPS)


def test_preflight_ceiling_record_holds_the_checkout_commit(preflight):
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=CHECKOUT, capture_output=True, text=True, check=True)
    record = read_ceiling(preflight.ceiling, required=())
    assert record.commit == head.stdout.strip()


def test_preflight_restores_the_hugging_face_settings_it_found(preflight):
    assert preflight.hub_after == {"HF_HUB_OFFLINE": None, "TRANSFORMERS_OFFLINE": None}


def test_preflight_leaves_pythons_global_random_state_as_it_found_it(preflight):
    assert preflight.random_after == preflight.random_before


def set_hub_settings(monkeypatch, settings):
    """Unset both Hugging Face variables for the test, then set those given."""
    for name in HUB_OFFLINE:
        monkeypatch.delenv(name, raising=False)
    for name, value in settings.items():
        monkeypatch.setenv(name, value)


@pytest.mark.parametrize("before", HUB_SETTINGS_FOUND)
def test_refuse_hub_downloads_sets_hugging_face_offline_within_the_block(before, monkeypatch):
    set_hub_settings(monkeypatch, before)
    with refuse_hub_downloads():
        inside = {name: os.environ.get(name) for name in HUB_OFFLINE}
    assert inside == {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}


@pytest.mark.parametrize(("before", "after"), HUB_SETTINGS_RESTORED)
def test_refuse_hub_downloads_restores_the_hugging_face_settings_after_the_block(before, after, monkeypatch):
    set_hub_settings(monkeypatch, before)
    with refuse_hub_downloads():
        pass
    assert {name: os.environ.get(name) for name in HUB_OFFLINE} == after


@pytest.mark.parametrize(("family", "host"), OFF_MACHINE)
def test_refuse_off_machine_fails_a_connection_off_the_machine(family, host):
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.settimeout(2.0)
        with refuse_off_machine(), pytest.raises(OffMachineRequest):
            sock.connect((host, 443))


def test_refuse_off_machine_lets_a_loopback_connection_through():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        address = listener.getsockname()
        with refuse_off_machine(), socket.create_connection(address, timeout=2.0) as client:
            peer = client.getpeername()
    assert peer == address


def test_preflight_step_that_leaves_the_machine_raises_off_machine_request_unchanged():
    def leave_the_machine(progress):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(2.0)
            sock.connect(("192.0.2.1", 443))

    with refuse_off_machine(), pytest.raises(OffMachineRequest):
        run_bounded("2b", "render", "a step that calls out", leave_the_machine)


def test_the_2b_render_step_fails_naming_a_render_harness_bug(
    pets_corpus, hand_plan, hand_phase_0, model_counter, monkeypatch
):
    def refuse(*_):
        raise HarnessBugError("a render the harness cannot make")

    monkeypatch.setattr("p2_assembly.preflight.render_task_texts", refuse)
    with pytest.raises(PreflightFailed, match="2b render: a render the harness cannot make"):
        run_stage_2b_worst_case(pets_corpus, hand_plan, hand_phase_0, model_counter)


def test_the_grader_step_grades_a_task_on_a_minimal_request_when_its_pattern_cannot_be_drawn(
    pets_corpus, hand_plan, hand_phase_0, model_counter, monkeypatch
):
    def reject(_gold):
        raise re.error("bad escape \\p at position 0")

    monkeypatch.setattr(hand_phase_0, "build_gold_request", reject)
    fallbacks = []
    run_stage_2b_worst_case(pets_corpus, hand_plan, hand_phase_0, model_counter, fallbacks)
    assert fallbacks == [task.query_id for task in hand_plan.request_tasks]


def run_preflight_over_no_steps(corpus, plan, tmp_path, monkeypatch, estimate):
    """run_preflight over the hand plan with both stages' worst-case steps replaced by none and stage 2a's estimator
    by `estimate`: the preflight's own checks of what the estimator returned or raised."""
    monkeypatch.setattr("p2_assembly.preflight.run_stage_2a_worst_case", lambda *_, **__: [])
    monkeypatch.setattr("p2_assembly.preflight.run_stage_2b_worst_case", lambda *_, **__: [])
    monkeypatch.setattr("p2_assembly.preflight.estimate_stage_2a", estimate)
    plan_path = tmp_path / "plan_2b.json"
    plan_path.write_text(json.dumps(asdict(plan)), encoding="utf-8")
    (tmp_path / "preflight").mkdir()
    return run_preflight(
        plan_path, tmp_path / "preflight", tmp_path / "ceiling.json", corpus=corpus, documents=[SMALL_W_GURU]
    )


@pytest.mark.usefixtures("cheap_preflight")
def test_preflight_fails_when_the_stage_2a_estimator_stops(pets_corpus, hand_plan, tmp_path, monkeypatch):
    def stop(*_, **__):
        raise EstimatorStopped("the estimator stopped on a lower bound over its limit")

    with pytest.raises(PreflightFailed, match="the estimator stopped on a lower bound over its limit"):
        run_preflight_over_no_steps(pets_corpus, hand_plan, tmp_path, monkeypatch, stop)


@pytest.mark.usefixtures("cheap_preflight")
def test_preflight_fails_when_stage_2a_ceiling_is_above_its_maximum(pets_corpus, hand_plan, tmp_path, monkeypatch):
    def over(*_, **__):
        record = unmeasured_ceiling()
        return replace(record, ceiling_minutes=record.maximum_minutes + 1)

    with pytest.raises(PreflightFailed, match="stage 2a's ceiling is above its maximum"):
        run_preflight_over_no_steps(pets_corpus, hand_plan, tmp_path, monkeypatch, over)
