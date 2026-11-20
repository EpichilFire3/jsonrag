"""One gate request and what stops the run at it (.spec/p2-assembly-card.md, Failure 36 and 38; ticket #65 criteria 1
and 2's spend half).

Before the measured run the gates send through OpenRouter: if a request is refused under the routing, including
`data_collection: "deny"`, or does not resolve to the pinned provider, the run stops and the user decides; when logged
cost reaches USD 3.00, the run stops. gates.send is the one door every gate request goes through, and it raises
GateStopped for each of those. Providers are compared by name (implementer ruling D7): the reply names the provider
OpenRouter reports for the endpoint, "DeepInfra", "Novita" or "Groq", as tests/remote/test_pinned_request_settings.py
uses them.

Answers come from the provider stub in tests/conftest.py on 127.0.0.1, and loopback_only refuses any other connection,
so no request reaches OpenRouter or Groq. A refusal is scripted ahead of a whole 200 reply, so a gate that retried the
refusal would be answered and the test would fail.
"""

import json

import pytest

from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.spend import CostLog, SpendCapReached
from p2_assembly.gates import Endpoint, GateStopped, send

pytestmark = pytest.mark.usefixtures("loopback_only")

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
HARD_CAP = 3.0
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
GEMMA = "google/gemma-4-31b-it"
GPT_OSS = "openai/gpt-oss-20b"
REPLY_PROVIDER = {DEEPSEEK: "DeepInfra", GEMMA: "Novita", GPT_OSS: "Groq"}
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


def completion_body(content, model, provider, *, cost=0.125):
    """A whole OpenRouter chat completion answering with content, reporting model and provider as the ones that
    served it."""
    payload = {
        "id": "gen-1763510400-stub",
        "provider": provider,
        "model": model,
        "object": "chat.completion",
        "created": 1763510400,
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15, "cost": cost},
    }
    return json.dumps(payload)


def cost_log_with_spend(path, logged):
    """A cost log at path, capped at USD 3.00, that already holds one paid DeepSeek call of logged dollars. The append
    that brings the logged total to the cap writes its row and then raises SpendCapReached
    (tests/remote/test_spend_control.py), so that stop is the arrangement here, not the behaviour under test."""
    log = CostLog(path, hard_cap=HARD_CAP)
    try:
        log.append(logged, False, model=DEEPSEEK, provider="DeepInfra")
    except SpendCapReached:
        return log
    return log


def gate_client(tmp_path, provider_stub, model, cost_log=None):
    """The client a gate sends on for model: an endpoint bound for the stub over an open workload's client factory,
    with a zero backoff base and a cache directory of the gate's own."""
    log = cost_log if cost_log is not None else CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
    endpoint = Endpoint(
        factory=ClientFactory(OPEN_WORKLOAD, log),
        api_key=API_KEY,
        base_url=provider_stub.base_url,
        backoff=0.0,
    )
    cache = tmp_path / "gate-cache"
    cache.mkdir(exist_ok=True)
    return endpoint.client(model, cache)


@pytest.mark.parametrize("model", MODELS)
def test_gate_send_returns_the_reply_of_the_pinned_provider(model, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", model, REPLY_PROVIDER[model]))
    client = gate_client(tmp_path, provider_stub, model)
    assert send(client, model, QUESTION).content == "GET /pets"


@pytest.mark.parametrize(("model", "provider"), OTHER_PROVIDERS)
def test_gate_send_stops_on_a_reply_from_a_provider_other_than_the_pin(model, provider, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", model, provider))
    client = gate_client(tmp_path, provider_stub, model)
    with pytest.raises(GateStopped):
        send(client, model, QUESTION)


@pytest.mark.parametrize(("status", "body"), ROUTING_REFUSALS)
def test_gate_send_stops_on_a_request_refused_under_the_routing(status, body, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", status, body)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", GEMMA, REPLY_PROVIDER[GEMMA]))
    client = gate_client(tmp_path, provider_stub, GEMMA)
    with pytest.raises(GateStopped):
        send(client, GEMMA, QUESTION)


def test_gate_send_routes_with_data_collection_denied(tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", GEMMA, REPLY_PROVIDER[GEMMA]))
    client = gate_client(tmp_path, provider_stub, GEMMA)
    send(client, GEMMA, QUESTION)
    assert provider_stub.received[0].body["provider"].get("data_collection") == "deny"


@pytest.mark.parametrize("logged", LOGGED_AT_OR_ABOVE_THE_CAP)
def test_gate_send_stops_when_logged_cost_has_reached_the_cap(logged, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, REPLY_PROVIDER[DEEPSEEK]))
    cost_log = cost_log_with_spend(tmp_path / "costs.tsv", logged)
    client = gate_client(tmp_path, provider_stub, DEEPSEEK, cost_log)
    with pytest.raises(GateStopped):
        send(client, DEEPSEEK, QUESTION)


@pytest.mark.parametrize("logged", LOGGED_AT_OR_ABOVE_THE_CAP)
def test_gate_send_sends_nothing_when_logged_cost_has_reached_the_cap(logged, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, REPLY_PROVIDER[DEEPSEEK]))
    cost_log = cost_log_with_spend(tmp_path / "costs.tsv", logged)
    client = gate_client(tmp_path, provider_stub, DEEPSEEK, cost_log)
    with pytest.raises(GateStopped):
        send(client, DEEPSEEK, QUESTION)
    assert provider_stub.received == []


def test_gate_send_stops_when_the_pinned_provider_never_answers(tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 503, TRANSIENT_BODY, times=8)
    client = gate_client(tmp_path, provider_stub, GPT_OSS)
    with pytest.raises(GateStopped):
        send(client, GPT_OSS, QUESTION)
