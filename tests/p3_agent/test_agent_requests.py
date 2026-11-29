"""Agent turns sent through the client factory's pinned client (.epf3/spec/p3-agent-card.md, Behaviour 3 and 18,
Failure 49, 50 and 55, Addendum 3; ticket #103 criteria 7 to 10).

Every agent request carries the pinned provider, temperature 0, seed 20261109, require_parameters,
`data_collection: "deny"`, no fallbacks and max_tokens 4,096; W-REST goes only to OpenRouter. Error statuses are retried
with backoff up to 8 attempts and never scored; after 8 the run pauses; a reply that arrives is never retried, even empty
or malformed. A reply served by another provider than the pin's pauses the run and is logged with its cost, but its row
and cached reply are discarded, so a resume sends the request again. A resumed task answers the calls already made from
the response cache and pays none twice. A call the provider refuses because the model's tool call does not parse, on
every attempt, ends the task with no plan and a row marked rejected (Addendum 8); any other error status still pauses.

Each test builds an agent client (is_agent) through the client factory for an open workload, bound for the provider
stub of tests/conftest.py with a zero backoff base, and runs one kennel task through run_agent_task. A rerun is a new
factory, cost log and response cache over the same paths, as a second process would build them. The stub's replies name
the requested model and DeepInfra, DeepSeek's pinned provider, unless a case says otherwise.
"""

import json

import pytest
from agent_fixtures import DEEPSEEK, FIND_ARGUMENTS, PLAN, build_tool_call_body, run_task

from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.pinned import OffPinProvider, ResponseCache, RunPaused
from jsonrag_eval.routing import RoutingError
from jsonrag_eval.spend import CostLog

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
RESTRICTED_WORKLOAD = "w-rest"
FAILURE_BODY = '{"error": {"message": "Provider returned error"}}'
REJECTED_BODY = (
    '{"error": {"message": "Upstream error from Groq: Failed to parse tool call arguments as JSON", "code": 502,'
    ' "metadata": {"provider_name": "Groq"}}}'
)

FIXED_SETTINGS = {"temperature": 0, "seed": 20261109, "max_tokens": 4096}
ROUTING_FLAGS = {"allow_fallbacks": False, "require_parameters": True, "data_collection": "deny"}

ARRIVED_REPLIES = [
    pytest.param("", id="empty"),
    pytest.param("not json", id="not-json"),
    pytest.param('{"requests": [', id="cut-off-json"),
]


def agent_client(tmp_path, provider_stub, workload=OPEN_WORKLOAD):
    """One run's agent client for DeepSeek: a new factory, cost log and response cache over the test's paths."""
    cache_directory = tmp_path / "responses"
    cache_directory.mkdir(exist_ok=True)
    factory = ClientFactory(workload, CostLog(tmp_path / "costs.tsv", hard_cap=3.0))
    return factory.pinned_llm(
        api_key=API_KEY,
        model=DEEPSEEK,
        cache=ResponseCache(cache_directory),
        base_url=provider_stub.base_url,
        backoff=0.0,
        is_agent=True,
    )


def answer_plan(provider_stub, build_completion_body, content=PLAN, *, cost=0.5, provider="DeepInfra"):
    """Script one reply answering with content."""
    body = build_completion_body(content, model=DEEPSEEK, provider=provider, cost=cost)
    provider_stub.answer("chat/completions", 200, body)


@pytest.fixture
def paused_mid_loop(tmp_path, provider_stub, kennels_index):
    """A first run of the explicit cell whose first turn asked for one find_operations call, answered at USD 0.25,
    and whose second turn's eight attempts all failed, which paused it: nine requests reached the stub."""
    body = build_tool_call_body([("call-1", "find_operations", FIND_ARGUMENTS)], cost=0.25)
    provider_stub.answer("chat/completions", 200, body)
    provider_stub.answer("chat/completions", 503, FAILURE_BODY, times=8)
    with pytest.raises(RunPaused):
        run_task(agent_client(tmp_path, provider_stub), "explicit", kennels_index)


@pytest.fixture
def paused_off_pin(tmp_path, provider_stub, build_completion_body, kennels_index):
    """A first run whose one reply was served by Chutes at USD 0.375, which paused it: one request reached the stub."""
    answer_plan(provider_stub, build_completion_body, cost=0.375, provider="Chutes")
    with pytest.raises(OffPinProvider):
        run_task(agent_client(tmp_path, provider_stub), "implicit", kennels_index)


def test_agent_request_carries_the_pinned_settings(tmp_path, provider_stub, build_completion_body, kennels_index):
    answer_plan(provider_stub, build_completion_body)
    run_task(agent_client(tmp_path, provider_stub), "implicit", kennels_index)
    body = provider_stub.read_chat_requests()[0]
    routing = body["provider"]
    assert (
        {key: body.get(key) for key in FIXED_SETTINGS},
        {key: routing.get(key) for key in ROUTING_FLAGS},
        ["deepinfra" in name.lower() for name in routing["order"]],
    ) == (FIXED_SETTINGS, ROUTING_FLAGS, [True])


def test_restricted_agent_client_bound_elsewhere_is_refused(tmp_path, provider_stub):
    with pytest.raises(RoutingError):
        agent_client(tmp_path, provider_stub, workload=RESTRICTED_WORKLOAD)
    assert provider_stub.received == []


def test_agent_task_retries_an_error_status_until_a_reply_arrives(
    tmp_path, provider_stub, build_completion_body, kennels_index
):
    provider_stub.answer("chat/completions", 503, FAILURE_BODY, times=7)
    answer_plan(provider_stub, build_completion_body)
    row = run_task(agent_client(tmp_path, provider_stub), "implicit", kennels_index)
    assert (row.plan, len(provider_stub.read_chat_requests())) == (PLAN, 8)


def test_agent_task_pauses_after_eight_failed_attempts(tmp_path, provider_stub, kennels_index):
    provider_stub.answer("chat/completions", 503, FAILURE_BODY, times=8)
    with pytest.raises(RunPaused):
        run_task(agent_client(tmp_path, provider_stub), "implicit", kennels_index)


def test_agent_task_sends_no_ninth_attempt(tmp_path, provider_stub, build_completion_body, kennels_index):
    provider_stub.answer("chat/completions", 503, FAILURE_BODY, times=8)
    answer_plan(provider_stub, build_completion_body)
    with pytest.raises(RunPaused):
        run_task(agent_client(tmp_path, provider_stub), "implicit", kennels_index)
    assert len(provider_stub.read_chat_requests()) == 8


def test_tool_call_rejected_on_every_attempt_ends_the_task_with_no_plan(tmp_path, provider_stub, kennels_index):
    provider_stub.answer("chat/completions", 502, REJECTED_BODY, times=8)
    row = run_task(agent_client(tmp_path, provider_stub), "explicit", kennels_index)
    assert (row.outcome, row.plan, row.is_rejected) == ("no plan", None, True)


def test_tool_call_rejected_on_every_attempt_uses_all_eight(
    tmp_path, provider_stub, build_completion_body, kennels_index
):
    provider_stub.answer("chat/completions", 502, REJECTED_BODY, times=8)
    answer_plan(provider_stub, build_completion_body)
    run_task(agent_client(tmp_path, provider_stub), "explicit", kennels_index)
    assert len(provider_stub.read_chat_requests()) == 8


def test_tool_call_rejected_as_a_client_error_ends_the_task_at_once(tmp_path, provider_stub, kennels_index):
    provider_stub.answer("chat/completions", 400, REJECTED_BODY)
    row = run_task(agent_client(tmp_path, provider_stub), "explicit", kennels_index)
    assert (row.is_rejected, len(provider_stub.read_chat_requests())) == (True, 1)


def test_rejected_task_keeps_the_calls_made_before_it(tmp_path, provider_stub, kennels_index):
    body = build_tool_call_body([("call-1", "find_operations", FIND_ARGUMENTS)], cost=0.25)
    provider_stub.answer("chat/completions", 200, body)
    provider_stub.answer("chat/completions", 502, REJECTED_BODY, times=8)
    row = run_task(agent_client(tmp_path, provider_stub), "explicit", kennels_index)
    assert ([call.name for call in row.calls], row.cost, row.is_rejected) == (["find_operations"], 0.25, True)


def test_rejection_that_clears_on_a_retry_is_graded_as_it_arrived(
    tmp_path, provider_stub, build_completion_body, kennels_index
):
    provider_stub.answer("chat/completions", 502, REJECTED_BODY, times=2)
    answer_plan(provider_stub, build_completion_body)
    row = run_task(agent_client(tmp_path, provider_stub), "explicit", kennels_index)
    assert (row.plan, row.is_rejected) == (PLAN, False)


@pytest.mark.parametrize(
    "message",
    [
        "tool call validation failed: attempted to call tool 'search' which was not in request.tools",
        "Failed to call a function. Please adjust your prompt. See 'failed_generation' for more details.",
    ],
    ids=["validation-failed", "failed-to-call"],
)
def test_other_tool_call_rejections_end_the_task_with_no_plan(message, tmp_path, provider_stub, kennels_index):
    body = json.dumps({"error": {"message": message, "code": "tool_use_failed"}})
    provider_stub.answer("chat/completions", 400, body)
    row = run_task(agent_client(tmp_path, provider_stub), "explicit", kennels_index)
    assert (row.outcome, row.is_rejected) == ("no plan", True)


CARRIED_BACK_BODY = json.dumps(
    {
        "error": {
            "message": "Provider returned error",
            "code": 400,
            "metadata": {
                "raw": json.dumps(
                    {
                        "object": "error",
                        "message": "Assistant tool call function.arguments must be valid JSON.",
                        "type": "BadRequest",
                        "param": None,
                        "code": 400,
                    }
                ),
                "provider_name": "Crusoe",
                "provider_code": "BadRequest",
            },
        }
    }
)


def test_unparseable_call_carried_back_ends_the_task_with_no_plan(tmp_path, provider_stub, kennels_index):
    """Crusoe returns the model's unparseable call, then refuses the turn whose history carries it back."""
    provider_stub.answer("chat/completions", 400, CARRIED_BACK_BODY)
    row = run_task(agent_client(tmp_path, provider_stub), "explicit", kennels_index)
    assert (row.outcome, row.is_rejected) == ("no plan", True)


def test_other_bad_gateway_still_pauses_after_eight_attempts(tmp_path, provider_stub, kennels_index):
    provider_stub.answer("chat/completions", 502, FAILURE_BODY, times=8)
    with pytest.raises(RunPaused):
        run_task(agent_client(tmp_path, provider_stub), "explicit", kennels_index)


@pytest.mark.parametrize("content", ARRIVED_REPLIES)
def test_arrived_reply_is_not_retried(content, tmp_path, provider_stub, build_completion_body, kennels_index):
    answer_plan(provider_stub, build_completion_body, content)
    answer_plan(provider_stub, build_completion_body)
    row = run_task(agent_client(tmp_path, provider_stub), "implicit", kennels_index)
    assert (row.plan, len(provider_stub.read_chat_requests())) == (content, 1)


def test_off_pin_reply_pauses_the_run(tmp_path, provider_stub, build_completion_body, kennels_index):
    answer_plan(provider_stub, build_completion_body, provider="Chutes")
    with pytest.raises(OffPinProvider):
        run_task(agent_client(tmp_path, provider_stub), "implicit", kennels_index)


@pytest.mark.usefixtures("paused_off_pin")
def test_off_pin_reply_is_sent_again_on_resume(tmp_path, provider_stub, build_completion_body, kennels_index):
    answer_plan(provider_stub, build_completion_body)
    row = run_task(agent_client(tmp_path, provider_stub), "implicit", kennels_index)
    assert (row.plan, len(provider_stub.read_chat_requests())) == (PLAN, 2)


@pytest.mark.usefixtures("paused_off_pin")
def test_off_pin_reply_is_logged_with_its_cost(tmp_path, read_logged_costs):
    assert read_logged_costs(tmp_path / "costs.tsv") == pytest.approx([0.375])


@pytest.mark.usefixtures("paused_mid_loop")
def test_resumed_task_answers_calls_already_made_from_the_cache(
    tmp_path, provider_stub, build_completion_body, kennels_index
):
    answer_plan(provider_stub, build_completion_body)
    row = run_task(agent_client(tmp_path, provider_stub), "explicit", kennels_index)
    assert (row.plan, len(provider_stub.read_chat_requests())) == (PLAN, 10)


@pytest.mark.usefixtures("paused_mid_loop")
def test_resumed_task_pays_no_call_twice(
    tmp_path, provider_stub, build_completion_body, kennels_index, read_logged_costs
):
    answer_plan(provider_stub, build_completion_body)
    run_task(agent_client(tmp_path, provider_stub), "explicit", kennels_index)
    assert read_logged_costs(tmp_path / "costs.tsv") == pytest.approx([0.25, 0.5])
