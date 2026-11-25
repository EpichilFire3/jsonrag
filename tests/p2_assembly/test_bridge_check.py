"""The bridge check (.spec/p2-assembly-card.md, Failure 37; ticket #65 criteria 3 and 5, implementer ruling D7).

Before the measured run a bridge check runs phase 0's 40 tasks on phase 0's own stub-minified render (its cycles-only
inlining) through OpenRouter to Groq. If validity differs from phase 0's first-sample rows by more than 3 points, the
run stops and the user decides. Phase 0's first sample is 33 of 40 valid
(experiments/phase_0/P0-llm-screen/runs/small.tsv), and one task is 2.5 points: 32, 33 and 34 valid are within 3 points
and pass; 31 and 35 are 5 points off and stop, and so does a check where no reply is valid, 82.5 points off.

On a stop the check records that it did not pass and raises the GateStopped itself, a refusal's ProviderError kept as
its cause (requirement 37: the run stops and the user decides). A pinned provider that never answers pauses the run
instead: RunPaused leaves the check with no record written, and a rerun resumes from its cache (requirements 39 and 45).

phase_0 is phase 0's own harness (its grader, prompt and render) over the hand pets corpus (tests/p2_assembly/
conftest.py), holding 40 pets tasks in place of the 40 real ones, with the first sample patched to the real one's shape:
the first 33 tasks valid, the last 7 not. The 33 of 40 arithmetic is the check's, not the corpus's, and the real first
sample is read once, by the last test. Replies come from the provider stub in tests/conftest.py standing in for OpenRouter (openrouter_stub),
every reply naming gpt-oss-20b and Groq, the provider OpenRouter reports for its pinned endpoint. Unless a test says
otherwise every reply is "not json", which phase 0's grader grades invalid; the counted cases answer the first N tasks
in phase 0's file order with the request phase 0's own selftest builds for the task's gold operation (Phase0.
build_gold_request, Python's global random seeded first), which the grader accepts. refuse_off_loopback
refuses any other connection, so no request reaches OpenRouter or Groq.
"""

import re

import pytest
from gate_stub import GPT_OSS, REPLY_PROVIDER

from jsonrag_eval.pinned import RunPaused
from jsonrag_eval.spend import CostLog
from p2_assembly.bridge_check import BridgeRecord, run_bridge_check
from p2_assembly.gates import BRIDGE_CHECK, DRY_RUN, GateError, GateStopped, read_gate_record, require_gates
from p2_assembly.phase_0 import read_first_sample

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

WITHIN_3_POINTS = [
    pytest.param(32, id="32-valid-one-task-below"),
    pytest.param(33, id="33-valid-as-phase-0"),
    pytest.param(34, id="34-valid-one-task-above"),
]

MORE_THAN_3_POINTS = [
    pytest.param(31, id="31-valid-two-tasks-below"),
    pytest.param(35, id="35-valid-two-tasks-above"),
]

HARD_CAP = 3.0
DATA_POLICY_REFUSAL = (
    '{"error": {"message": "No endpoints found matching your data policy (Paid model training). '
    'Configure: https://openrouter.ai/settings/privacy", "code": 404}}'
)
TRANSIENT_BODY = '{"error": {"message": "Provider returned error", "code": 503}}'
TASKS = 40
FIRST_SAMPLE_VALID = 33


@pytest.fixture(scope="module")
def pets_phase_0(make_pets_phase_0):
    """Phase 0's harness over the pets corpus, holding 40 tasks."""
    return make_pets_phase_0(TASKS)


@pytest.fixture
def phase_0(pets_phase_0, monkeypatch):
    """pets_phase_0, with phase 0's first sample read as 33 of its 40 tasks valid, in file order."""
    first_sample = {task.id: number < FIRST_SAMPLE_VALID for number, task in enumerate(pets_phase_0.read_tasks())}
    monkeypatch.setattr("p2_assembly.bridge_check.read_first_sample", lambda: first_sample)
    return pets_phase_0


@pytest.fixture(scope="module")
def valid_bridge_replies(pets_phase_0, build_valid_reply):
    """The 40 tasks in file order, each with a reply phase 0's grader accepts, as (task, reply)."""
    return [(task, build_valid_reply(pets_phase_0, task)) for task in pets_phase_0.read_tasks()]


@pytest.fixture
def build_bridge_contents(pets_phase_0, valid_bridge_replies):
    """Build the contents the stub answers the bridge check with: a valid reply for the first `valid` tasks in file
    order, by the task's user turn. The stub answers every other task with UNSCRIPTED_CONTENT, which phase 0's grader
    grades invalid."""

    def build_bridge_contents(valid):
        return {pets_phase_0.build_user_text(task): reply for task, reply in valid_bridge_replies[:valid]}

    return build_bridge_contents


@pytest.fixture
def bridge_endpoint(tmp_path, openrouter_stub, make_gate_endpoint):
    """The endpoint the bridge check sends through: bound for the stub, over an empty cost log capped at USD 3.00."""
    return make_gate_endpoint(openrouter_stub, CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP))


@pytest.fixture
def gate_directory(tmp_path):
    """The empty directory the gates record in for one test."""
    directory = tmp_path / "gates"
    directory.mkdir()
    return directory


def test_bridge_check_stops_when_no_reply_is_valid(phase_0, bridge_endpoint, gate_directory):
    with pytest.raises(GateStopped):
        run_bridge_check(bridge_endpoint, phase_0, gate_directory)


def test_bridge_check_sends_phase_0s_40_tasks(phase_0, openrouter_stub, bridge_endpoint, gate_directory):
    with pytest.raises(GateStopped):
        run_bridge_check(bridge_endpoint, phase_0, gate_directory)
    assert len(openrouter_stub.read_chat_requests()) == TASKS


def test_bridge_check_routes_every_task_to_groq(phase_0, openrouter_stub, bridge_endpoint, gate_directory):
    with pytest.raises(GateStopped):
        run_bridge_check(bridge_endpoint, phase_0, gate_directory)
    routed = [
        [("groq" in name.lower()) for name in body["provider"]["order"]]
        for body in openrouter_stub.read_chat_requests()
    ]
    assert routed == [[True]] * TASKS


def test_bridge_check_sends_phase_0s_own_render_of_each_task(phase_0, openrouter_stub, bridge_endpoint, gate_directory):
    expected = sorted(phase_0.build_user_text(task) for task in phase_0.read_tasks())
    with pytest.raises(GateStopped):
        run_bridge_check(bridge_endpoint, phase_0, gate_directory)
    sent = sorted(
        message["content"]
        for body in openrouter_stub.read_chat_requests()
        for message in body["messages"]
        if message["role"] == "user"
    )
    assert sent == expected


def test_stopped_bridge_check_leaves_the_measured_run_refused(phase_0, bridge_endpoint, gate_directory):
    with pytest.raises(GateStopped):
        run_bridge_check(bridge_endpoint, phase_0, gate_directory)
    with pytest.raises(GateError, match=re.escape(BRIDGE_CHECK)):
        require_gates(gate_directory)


def test_stopped_bridge_check_records_that_it_did_not_pass(phase_0, bridge_endpoint, gate_directory, list_record_files):
    with pytest.raises(GateStopped):
        run_bridge_check(bridge_endpoint, phase_0, gate_directory)
    records = [read_gate_record(BridgeRecord, path) for path in list_record_files(gate_directory)]
    assert [record.has_passed for record in records] == [False]


def test_bridge_check_stop_on_a_refusal_keeps_the_provider_error_as_its_cause(
    phase_0, openrouter_stub, bridge_endpoint, gate_directory
):
    openrouter_stub.refuse_model(GPT_OSS, 404, DATA_POLICY_REFUSAL)
    with pytest.raises(GateStopped) as stopped:
        run_bridge_check(bridge_endpoint, phase_0, gate_directory)
    assert type(stopped.value.__cause__).__name__ == "ProviderError"


def test_bridge_check_pauses_the_run_when_the_pinned_provider_never_answers(
    phase_0, openrouter_stub, bridge_endpoint, gate_directory
):
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    with pytest.raises(RunPaused):
        run_bridge_check(bridge_endpoint, phase_0, gate_directory)


def test_paused_bridge_check_writes_no_record(
    phase_0, openrouter_stub, bridge_endpoint, gate_directory, list_record_files
):
    openrouter_stub.refuse_model(GPT_OSS, 503, TRANSIENT_BODY)
    with pytest.raises(RunPaused):
        run_bridge_check(bridge_endpoint, phase_0, gate_directory)
    assert list_record_files(gate_directory) == []


def test_gold_requests_are_valid_under_phase_0s_grader(pets_phase_0, valid_bridge_replies):
    graded = [pets_phase_0.is_valid(task, reply) for task, reply in valid_bridge_replies]
    assert graded == [True] * TASKS


@pytest.mark.parametrize("valid", WITHIN_3_POINTS)
def test_bridge_check_passes_within_3_points_of_phase_0s_first_sample(
    valid, phase_0, openrouter_stub, bridge_endpoint, gate_directory, build_bridge_contents
):
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], contents=build_bridge_contents(valid))
    record = run_bridge_check(bridge_endpoint, phase_0, gate_directory)
    assert record.has_passed is True


@pytest.mark.parametrize("valid", WITHIN_3_POINTS)
def test_bridge_check_records_its_valid_count_beside_phase_0s(
    valid, phase_0, openrouter_stub, bridge_endpoint, gate_directory, build_bridge_contents
):
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], contents=build_bridge_contents(valid))
    record = run_bridge_check(bridge_endpoint, phase_0, gate_directory)
    assert (record.was_valid, record.is_valid) == (33, valid)


@pytest.mark.parametrize("valid", MORE_THAN_3_POINTS)
def test_bridge_check_stops_more_than_3_points_from_phase_0s_first_sample(
    valid, phase_0, openrouter_stub, bridge_endpoint, gate_directory, build_bridge_contents
):
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], contents=build_bridge_contents(valid))
    with pytest.raises(GateStopped):
        run_bridge_check(bridge_endpoint, phase_0, gate_directory)


def test_passed_bridge_check_is_recorded_for_the_measured_run(
    phase_0, openrouter_stub, bridge_endpoint, gate_directory, build_bridge_contents
):
    openrouter_stub.answer_model(GPT_OSS, provider=REPLY_PROVIDER[GPT_OSS], contents=build_bridge_contents(33))
    run_bridge_check(bridge_endpoint, phase_0, gate_directory)
    with pytest.raises(GateError) as refused:
        require_gates(gate_directory)
    message = str(refused.value)
    assert (BRIDGE_CHECK in message, DRY_RUN in message) == (False, True)


def test_bridge_reference_is_phase_0s_first_sample_of_40_tasks_with_33_valid():
    sample = read_first_sample()
    assert (len(sample), sum(sample.values())) == (40, 33)
