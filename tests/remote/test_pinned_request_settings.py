"""What every stage 2b request carries (.spec/p2-assembly-card.md, Behaviour 18 and Technical constraints;
ticket #64 criteria 1 to 3): temperature 0, seed 20261109, max_tokens 1,024, usage reporting and no
response_format; OpenRouter routing that names the model's one endpoint with fallbacks off, required
parameters on and data collection denied; reasoning disabled for DeepSeek and Gemma and set to low effort for
gpt-oss-20b.

Each test builds a pinned client through the client factory for an open workload, points it at the provider
stub, makes one call, and reads the JSON body as it reached the stub. The stub's reply names the requested
model and the provider OpenRouter reports for its pinned endpoint, so nothing in the reply disagrees with the
pin. The usage and reasoning field shapes are OpenRouter's documented request fields (ledger rulings 1 and 2);
the endpoint is matched by the provider's name, since the spec gives names, not slugs (ruling 3).
"""

import json

import pytest

from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.pinned import ResponseCache
from jsonrag_eval.spend import CostLog

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
GEMMA = "google/gemma-4-31b-it"
GPT_OSS = "openai/gpt-oss-20b"
REPLY_PROVIDER = {DEEPSEEK: "DeepInfra", GEMMA: "Novita", GPT_OSS: "Groq"}
QUESTION = [ChatMessage(role="user", content="Which operation lists the pets?")]

MODELS = [
    pytest.param(DEEPSEEK, id="deepseek-v4.1-flash"),
    pytest.param(GEMMA, id="gemma-4-31b"),
    pytest.param(GPT_OSS, id="gpt-oss-20b"),
]

FIXED_SETTINGS = [
    pytest.param("temperature", 0, id="temperature-0"),
    pytest.param("seed", 20261109, id="seed-20261109"),
    pytest.param("max_tokens", 1024, id="max-tokens-1024"),
    pytest.param("usage", {"include": True}, id="usage-reporting-on"),
]

ROUTING_FLAGS = [
    pytest.param("allow_fallbacks", False, id="fallbacks-off"),
    pytest.param("require_parameters", True, id="required-parameters-on"),
    pytest.param("data_collection", "deny", id="data-collection-denied"),
]

PINNED_ENDPOINTS = [
    pytest.param(DEEPSEEK, "deepinfra", id="deepseek-on-deepinfra"),
    pytest.param(GEMMA, "novita", id="gemma-on-novita"),
    pytest.param(GPT_OSS, "groq", id="gpt-oss-on-groq"),
]

PINNED_PRECISIONS = [
    pytest.param(DEEPSEEK, ["fp8"], id="deepseek-fp8"),
    pytest.param(GEMMA, ["bf16"], id="gemma-bf16"),
]

REASONING_OFF_MODELS = [
    pytest.param(DEEPSEEK, id="deepseek-v4.1-flash"),
    pytest.param(GEMMA, id="gemma-4-31b"),
]

# (reasoning.enabled, reasoning.effort) for the two documented ways OpenRouter turns reasoning off.
REASONING_OFF = [(False, None), (None, "none"), (False, "none")]


def completion_body(content, model, *, cost=0.125):
    """A whole OpenRouter chat completion from the model's pinned endpoint, answering with content."""
    payload = {
        "id": "gen-1763510400-stub",
        "provider": REPLY_PROVIDER[model],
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


def pinned_client(tmp_path, provider_stub, model):
    """A pinned client the client factory builds for an open workload, bound for the stub, whose one reply
    is scripted, with a zero backoff base."""
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", model))
    cache_directory = tmp_path / "responses"
    cache_directory.mkdir(exist_ok=True)
    factory = ClientFactory(OPEN_WORKLOAD, CostLog(tmp_path / "costs.tsv", hard_cap=3.0))
    return factory.pinned_llm(
        api_key=API_KEY,
        model=model,
        cache=ResponseCache(cache_directory),
        base_url=provider_stub.base_url,
        backoff=0.0,
    )


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize(("key", "expected"), FIXED_SETTINGS)
def test_pinned_request_carries_the_fixed_setting(key, expected, model, tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub, model)
    chat.complete(QUESTION)
    assert provider_stub.received[0].body.get(key) == expected


@pytest.mark.parametrize("model", MODELS)
def test_pinned_request_sends_no_response_format(model, tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub, model)
    chat.complete(QUESTION)
    assert "response_format" not in provider_stub.received[0].body


@pytest.mark.parametrize("model", MODELS)
def test_pinned_request_names_the_model(model, tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub, model)
    chat.complete(QUESTION)
    assert provider_stub.received[0].body["model"] == model


def test_pinned_request_sends_the_messages_in_order(tmp_path, provider_stub):
    messages = [
        ChatMessage(role="system", content="Answer with one HTTP method and path."),
        ChatMessage(role="user", content="Which operation lists the pets?"),
    ]
    chat = pinned_client(tmp_path, provider_stub, DEEPSEEK)
    chat.complete(messages)
    assert provider_stub.received[0].body["messages"] == [
        {"role": "system", "content": "Answer with one HTTP method and path."},
        {"role": "user", "content": "Which operation lists the pets?"},
    ]


@pytest.mark.parametrize(("model", "provider_name"), PINNED_ENDPOINTS)
def test_pinned_request_routing_names_the_model_one_endpoint(model, provider_name, tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub, model)
    chat.complete(QUESTION)
    order = provider_stub.received[0].body["provider"]["order"]
    assert [provider_name in name.lower() for name in order] == [True]


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize(("key", "expected"), ROUTING_FLAGS)
def test_pinned_request_routing_sets_the_fixed_flag(key, expected, model, tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub, model)
    chat.complete(QUESTION)
    assert provider_stub.received[0].body["provider"].get(key) == expected


@pytest.mark.parametrize(("model", "quantizations"), PINNED_PRECISIONS)
def test_pinned_request_routing_pins_the_endpoint_precision(model, quantizations, tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub, model)
    chat.complete(QUESTION)
    assert provider_stub.received[0].body["provider"].get("quantizations") == quantizations


@pytest.mark.parametrize("model", REASONING_OFF_MODELS)
def test_pinned_request_disables_reasoning(model, tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub, model)
    chat.complete(QUESTION)
    reasoning = provider_stub.received[0].body["reasoning"]
    assert (reasoning.get("enabled"), reasoning.get("effort")) in REASONING_OFF


def test_pinned_request_sets_low_reasoning_effort_for_gpt_oss(tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub, GPT_OSS)
    chat.complete(QUESTION)
    assert provider_stub.received[0].body["reasoning"].get("effort") == "low"
