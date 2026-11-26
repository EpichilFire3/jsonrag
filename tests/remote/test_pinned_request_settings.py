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

FIXED_SETTINGS = {"temperature": 0, "seed": 20261109, "max_tokens": 1024, "usage": {"include": True}}

ROUTING_FLAGS = {"allow_fallbacks": False, "require_parameters": True, "data_collection": "deny"}

PINNED_ENDPOINT = {DEEPSEEK: "deepinfra", GEMMA: "novita", GPT_OSS: "groq"}

PINNED_PRECISION = {DEEPSEEK: ["fp8"], GEMMA: ["bf16"]}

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
def test_pinned_request_carries_the_fixed_body_for_its_model(model, tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub, model)
    chat.complete(QUESTION)
    body = provider_stub.received[0].body
    routing = body["provider"]
    reasoning = body["reasoning"]
    reasoning_is_fixed = (
        reasoning.get("effort") == "low"
        if model == GPT_OSS
        else (reasoning.get("enabled"), reasoning.get("effort")) in REASONING_OFF
    )
    assert (
        {key: body.get(key) for key in FIXED_SETTINGS},
        "response_format" in body,
        body["model"],
        [PINNED_ENDPOINT[model] in name.lower() for name in routing["order"]],
        {key: routing.get(key) for key in ROUTING_FLAGS},
        routing.get("quantizations") if model in PINNED_PRECISION else None,
        reasoning_is_fixed,
    ) == (
        FIXED_SETTINGS,
        False,
        model,
        [True],
        ROUTING_FLAGS,
        PINNED_PRECISION.get(model),
        True,
    )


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
