"""One gate request and what stops the run at it (.spec/p2-assembly-card.md, Failure 36 and 38; ticket #65 criteria 1
and 2's spend half).

Before the measured run the gates send through OpenRouter: if a request is refused under the routing, including
`data_collection: "deny"`, or does not resolve to the pinned provider, the run stops and the user decides; when logged
cost reaches USD 3.00, the run stops. gates.send is the one door every gate request goes through, and it raises
GateStopped for each of those, with the client's own failure (ProviderError, SpendCapReached) kept as its cause.
Providers are compared by name (implementer ruling D7): the reply names the provider OpenRouter reports for the
endpoint, "DeepInfra", "Novita" or "Groq" (tests/p2_assembly/gate_stub.py).

A pinned provider that never answers is not a stop: the client's RunPaused pauses the run, which resumes from the
response cache (requirements 39 and 45, round 3 R3-1), so it leaves gates.send unchanged.

Answers come from the provider stub in tests/conftest.py on 127.0.0.1, scripted per attempt, and
no_hosted_endpoint_off_loopback refuses any other connection, so no request reaches OpenRouter or Groq. A refusal is
scripted ahead of a whole 200 reply, so a gate that retried the refusal would be answered and the test would fail.
"""

import pytest
from gate_stub import DEEPSEEK, GEMMA, GPT_OSS, REPLY_PROVIDER

from jsonrag_eval.clients import ChatMessage
from jsonrag_eval.pinned import RunPaused
from jsonrag_eval.spend import CostLog, SpendCapReached
from p2_assembly.gates import GateStopped, send

pytestmark = pytest.mark.usefixtures("no_hosted_endpoint_off_loopback")

HARD_CAP = 3.0
REPLY_COST = 0.125
QUESTION = (ChatMessage(role="user", content="Which operation lists the pets?"),)
DATA_POLICY_REFUSAL = (
    '{"error": {"message": "No endpoints found matching your data policy (Paid model training). '
    'Configure: https://openrouter.ai/settings/privacy", "code": 404}}'
)
PARAMETERS_REFUSAL = (
    '{"error": {"message": "No endpoints found that can handle the requested parameters.", "code": 404}}'
)
TRANSIENT_BODY = '{"error": {"message": "Provider returned error", "code": 503}}'

MODELS = [
    pytest.param(DEEPSEEK, id="deepseek-v4.1-flash"),
    pytest.param(GEMMA, id="gemma-4-31b"),
    pytest.param(GPT_OSS, id="gpt-oss-20b"),
]

OTHER_PROVIDERS = [
    pytest.param(DEEPSEEK, "Together", id="deepseek-answered-by-together"),
    pytest.param(GEMMA, "Together", id="gemma-answered-by-together"),
    pytest.param(GPT_OSS, "Cerebras", id="gpt-oss-answered-by-cerebras"),
    pytest.param(DEEPSEEK, "Novita", id="deepseek-answered-by-another-pins-provider"),
]

ROUTING_REFUSALS = [
    pytest.param(404, DATA_POLICY_REFUSAL, id="404-data-collection-deny"),
    pytest.param(404, PARAMETERS_REFUSAL, id="404-required-parameters"),
]

LOGGED_AT_OR_ABOVE_THE_CAP = [
    pytest.param(3.0, id="logged-total-at-the-cap"),
    pytest.param(3.25, id="logged-total-above-the-cap"),
]


@pytest.fixture
def make_gate_client(tmp_path, provider_stub, make_gate_endpoint):
    """Make the client a gate sends on for a model: the gate endpoint bound for the stub over the cost log given (an
    empty one capped at USD 3.00 when none is), with a cache directory of the gate's own."""

    def make(model, cost_log=None):
        log = cost_log if cost_log is not None else CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
        cache = tmp_path / "gate-cache"
        cache.mkdir(exist_ok=True)
        return make_gate_endpoint(provider_stub, log).make_client(model, cache)

    return make


@pytest.mark.parametrize("model", MODELS)
def test_gate_send_returns_the_reply_of_the_pinned_provider(model, provider_stub, make_gate_client):
    provider_stub.answer_completion("GET /pets", cost=REPLY_COST, model=model, provider=REPLY_PROVIDER[model])
    client = make_gate_client(model)
    assert send(client, model, QUESTION).content == "GET /pets"


@pytest.mark.parametrize(("model", "provider"), OTHER_PROVIDERS)
def test_gate_send_stops_on_a_reply_from_a_provider_other_than_the_pin(
    model, provider, provider_stub, make_gate_client
):
    provider_stub.answer_completion("GET /pets", cost=REPLY_COST, model=model, provider=provider)
    client = make_gate_client(model)
    with pytest.raises(GateStopped):
        send(client, model, QUESTION)


@pytest.mark.parametrize(("status", "body"), ROUTING_REFUSALS)
def test_gate_send_stops_on_a_request_refused_under_the_routing(status, body, provider_stub, make_gate_client):
    provider_stub.answer("chat/completions", status, body)
    provider_stub.answer_completion("GET /pets", cost=REPLY_COST, model=GEMMA, provider=REPLY_PROVIDER[GEMMA])
    client = make_gate_client(GEMMA)
    with pytest.raises(GateStopped):
        send(client, GEMMA, QUESTION)


@pytest.mark.parametrize(("status", "body"), ROUTING_REFUSALS)
def test_gate_send_stop_on_a_refusal_keeps_the_provider_error_as_its_cause(
    status, body, provider_stub, make_gate_client
):
    provider_stub.answer("chat/completions", status, body)
    client = make_gate_client(GEMMA)
    with pytest.raises(GateStopped) as stopped:
        send(client, GEMMA, QUESTION)
    assert type(stopped.value.__cause__).__name__ == "ProviderError"


def test_gate_send_routes_with_data_collection_denied(provider_stub, make_gate_client):
    provider_stub.answer_completion("GET /pets", cost=REPLY_COST, model=GEMMA, provider=REPLY_PROVIDER[GEMMA])
    client = make_gate_client(GEMMA)
    send(client, GEMMA, QUESTION)
    assert provider_stub.read_chat_requests()[0]["provider"].get("data_collection") == "deny"


@pytest.mark.parametrize("logged", LOGGED_AT_OR_ABOVE_THE_CAP)
def test_gate_send_stops_when_logged_cost_has_reached_the_cap(
    logged, tmp_path, provider_stub, make_gate_client, build_spent_cost_log
):
    provider_stub.answer_completion("GET /pets", cost=REPLY_COST, model=DEEPSEEK, provider=REPLY_PROVIDER[DEEPSEEK])
    client = make_gate_client(DEEPSEEK, build_spent_cost_log(tmp_path / "costs.tsv", logged))
    with pytest.raises(GateStopped):
        send(client, DEEPSEEK, QUESTION)


@pytest.mark.parametrize("logged", LOGGED_AT_OR_ABOVE_THE_CAP)
def test_gate_send_stop_at_the_cap_keeps_spend_cap_reached_as_its_cause(
    logged, tmp_path, provider_stub, make_gate_client, build_spent_cost_log
):
    provider_stub.answer_completion("GET /pets", cost=REPLY_COST, model=DEEPSEEK, provider=REPLY_PROVIDER[DEEPSEEK])
    client = make_gate_client(DEEPSEEK, build_spent_cost_log(tmp_path / "costs.tsv", logged))
    with pytest.raises(GateStopped) as stopped:
        send(client, DEEPSEEK, QUESTION)
    assert isinstance(stopped.value.__cause__, SpendCapReached)


@pytest.mark.parametrize("logged", LOGGED_AT_OR_ABOVE_THE_CAP)
def test_gate_send_sends_nothing_when_logged_cost_has_reached_the_cap(
    logged, tmp_path, provider_stub, make_gate_client, build_spent_cost_log
):
    provider_stub.answer_completion("GET /pets", cost=REPLY_COST, model=DEEPSEEK, provider=REPLY_PROVIDER[DEEPSEEK])
    client = make_gate_client(DEEPSEEK, build_spent_cost_log(tmp_path / "costs.tsv", logged))
    with pytest.raises(GateStopped):
        send(client, DEEPSEEK, QUESTION)
    assert provider_stub.received == []


def test_gate_send_pauses_the_run_when_the_pinned_provider_never_answers(provider_stub, make_gate_client):
    provider_stub.answer("chat/completions", 503, TRANSIENT_BODY, times=8)
    client = make_gate_client(GPT_OSS)
    with pytest.raises(RunPaused):
        send(client, GPT_OSS, QUESTION)
