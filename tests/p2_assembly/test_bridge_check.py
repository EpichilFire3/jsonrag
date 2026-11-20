"""The bridge check (.spec/p2-assembly-card.md, Failure 37; ticket #65 criteria 3 and 5, implementer ruling D7).

Before the measured run a bridge check runs phase 0's 40 tasks on phase 0's own stub-minified render (its cycles-only
inlining) through OpenRouter to Groq. If validity differs from phase 0's first-sample rows by more than 3 points, the
run stops and the user decides. Phase 0's first sample is 33 of 40 valid
(experiments/phase_0/P0-llm-screen/runs/small.tsv), and one task is 2.5 points: 32, 33 and 34 valid are within 3 points
and pass; 31 and 35 are 5 points off and stop, and so does a check where no reply is valid, 82.5 points off.

phase_0 reads phase 0's harness by path over the built corpus, read-only data read for real (tests/p2_assembly/
conftest.py). The no-valid-reply cases are answered by the provider stub in tests/conftest.py, every reply naming
gpt-oss-20b and Groq, the provider OpenRouter reports for its pinned endpoint, in words no grader of a request accepts.
The counted cases are answered by GateStub (tests/p2_assembly/gate_stub.py) by each task's user turn: the first N tasks
in phase 0's file order get the request phase 0's own selftest builds for the task's gold operation, which phase 0's
grader accepts, and the rest get "not json". loopback_only refuses any other connection, so no request reaches
OpenRouter or Groq.

Ruling D7 adds a free regression check: phase 0's 40 tasks re-render to the input token counts phase 0 recorded.
"""

import json
import re

import pytest
from gate_stub import bridge_contents, valid_reply

from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.spend import CostLog
from p2_assembly.bridge_check import run_bridge_check
from p2_assembly.gates import BRIDGE_CHECK, DRY_RUN, Endpoint, GateError, GateStopped, require_gates
from p2_assembly.phase_0 import check_input_tokens, read_first_sample

pytestmark = pytest.mark.usefixtures("loopback_only")

WITHIN_3_POINTS = [
    pytest.param(32, id="32-valid-one-task-below"),
    pytest.param(33, id="33-valid-as-phase-0"),
    pytest.param(34, id="34-valid-one-task-above"),
]

MORE_THAN_3_POINTS = [
    pytest.param(31, id="31-valid-two-tasks-below"),
    pytest.param(35, id="35-valid-two-tasks-above"),
]

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
HARD_CAP = 3.0
GPT_OSS = "openai/gpt-oss-20b"
TASKS = 40
INVALID_REPLY = "I cannot help with that request."
# Each reply's cost, binary-exact: 40 of them are about USD 0.00004, far below the cap.
REPLY_COST = 2**-20


def bridge_reply(content):
    """A whole OpenRouter chat completion from gpt-oss-20b on Groq, answering with content."""
    payload = {
        "id": "gen-1763510400-stub",
        "provider": "Groq",
        "model": GPT_OSS,
        "object": "chat.completion",
        "created": 1763510400,
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": {"prompt_tokens": 412, "completion_tokens": 9, "total_tokens": 421, "cost": REPLY_COST},
    }
    return json.dumps(payload)


def invalid_bridge(tmp_path, provider_stub):
    """The stub scripted to answer all 40 tasks with a reply no grader accepts, and the endpoint and gate directory a
    bridge check is given."""
    provider_stub.answer("chat/completions", 200, bridge_reply(INVALID_REPLY), times=TASKS)
    endpoint = Endpoint(
        factory=ClientFactory(OPEN_WORKLOAD, CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)),
        api_key=API_KEY,
        base_url=provider_stub.base_url,
        backoff=0.0,
    )
    directory = tmp_path / "gates"
    directory.mkdir()
    return endpoint, directory


def chat_requests(provider_stub):
    """The JSON bodies of the chat completion requests the stub received, in order."""
    return [received.body for received in provider_stub.received if received.path.endswith("/chat/completions")]


def test_bridge_check_stops_when_no_reply_is_valid(phase_0, tmp_path, provider_stub):
    endpoint, directory = invalid_bridge(tmp_path, provider_stub)
    with pytest.raises(GateStopped):
        run_bridge_check(endpoint, phase_0, directory)


def test_bridge_check_sends_phase_0s_40_tasks(phase_0, tmp_path, provider_stub):
    endpoint, directory = invalid_bridge(tmp_path, provider_stub)
    with pytest.raises(GateStopped):
        run_bridge_check(endpoint, phase_0, directory)
    assert len(chat_requests(provider_stub)) == 40


def test_bridge_check_routes_every_task_to_groq(phase_0, tmp_path, provider_stub):
    endpoint, directory = invalid_bridge(tmp_path, provider_stub)
    with pytest.raises(GateStopped):
        run_bridge_check(endpoint, phase_0, directory)
    routed = [[("groq" in name.lower()) for name in body["provider"]["order"]] for body in chat_requests(provider_stub)]
    assert routed == [[True]] * 40


def test_bridge_check_sends_phase_0s_own_render_of_each_task(phase_0, tmp_path, provider_stub):
    expected = sorted(phase_0.user_text(task) for task in phase_0.tasks())
    endpoint, directory = invalid_bridge(tmp_path, provider_stub)
    with pytest.raises(GateStopped):
        run_bridge_check(endpoint, phase_0, directory)
    sent = sorted(
        message["content"]
        for body in chat_requests(provider_stub)
        for message in body["messages"]
        if message["role"] == "user"
    )
    assert sent == expected


def test_stopped_bridge_check_leaves_the_measured_run_refused(phase_0, tmp_path, provider_stub):
    endpoint, directory = invalid_bridge(tmp_path, provider_stub)
    with pytest.raises(GateStopped):
        run_bridge_check(endpoint, phase_0, directory)
    with pytest.raises(GateError, match=re.escape(BRIDGE_CHECK)):
        require_gates(directory)


def counted_bridge(tmp_path, gate_stub, phase_0, phase_0_selftest, valid):
    """The bridge check run against GateStub with `valid` of the 40 tasks answered validly, recording in the test's
    gate directory."""
    gate_stub.contents = bridge_contents(phase_0, phase_0_selftest, valid)
    endpoint = Endpoint(
        factory=ClientFactory(OPEN_WORKLOAD, CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)),
        api_key=API_KEY,
        base_url=gate_stub.base_url,
        backoff=0.0,
    )
    directory = tmp_path / "gates"
    directory.mkdir(exist_ok=True)
    return run_bridge_check(endpoint, phase_0, directory)


def test_selftest_replies_are_valid_under_phase_0s_grader(phase_0, phase_0_selftest):
    tasks = phase_0.tasks()
    graded = [phase_0.is_valid(task, valid_reply(phase_0, phase_0_selftest, task)) for task in tasks]
    assert graded == [True] * 40


@pytest.mark.parametrize("valid", WITHIN_3_POINTS)
def test_bridge_check_passes_within_3_points_of_phase_0s_first_sample(
    valid, tmp_path, gate_stub, phase_0, phase_0_selftest
):
    record = counted_bridge(tmp_path, gate_stub, phase_0, phase_0_selftest, valid)
    assert record.passed is True


@pytest.mark.parametrize("valid", WITHIN_3_POINTS)
def test_bridge_check_records_its_valid_count_beside_phase_0s(valid, tmp_path, gate_stub, phase_0, phase_0_selftest):
    record = counted_bridge(tmp_path, gate_stub, phase_0, phase_0_selftest, valid)
    assert (record.was_valid, record.is_valid) == (33, valid)


@pytest.mark.parametrize("valid", MORE_THAN_3_POINTS)
def test_bridge_check_stops_more_than_3_points_from_phase_0s_first_sample(
    valid, tmp_path, gate_stub, phase_0, phase_0_selftest
):
    with pytest.raises(GateStopped):
        counted_bridge(tmp_path, gate_stub, phase_0, phase_0_selftest, valid)


def test_passed_bridge_check_is_recorded_for_the_measured_run(tmp_path, gate_stub, phase_0, phase_0_selftest):
    counted_bridge(tmp_path, gate_stub, phase_0, phase_0_selftest, 33)
    with pytest.raises(GateError) as refused:
        require_gates(tmp_path / "gates")
    message = str(refused.value)
    assert (BRIDGE_CHECK in message, DRY_RUN in message) == (False, True)


def test_bridge_reference_is_phase_0s_first_sample_of_40_tasks_with_33_valid():
    sample = read_first_sample()
    assert (len(sample), sum(sample.values())) == (40, 33)


def test_phase_0_tasks_still_render_to_their_recorded_input_token_counts(phase_0):
    assert check_input_tokens(phase_0) == []
