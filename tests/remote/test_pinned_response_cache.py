"""Resuming a paused stage 2b run from the response cache (.spec/p2-assembly-card.md, Failure 39 and Addendum 1
Failure 45; ticket #64 criterion 6). A pause is a clean stop; rerunning the same command resumes it: calls
already in the response cache are not sent again and cost nothing, so the logged cost rises only by the new
calls. The cache keeps one entry per accepted reply, keyed by the endpoint, the full request body and a repeat
tag, so a repeat of the same request is a separate entry.

A rerun is a new client factory, cost log and response cache over the same cost log path and cache directory,
as a second process would build them. The paused first run is arranged through the same pinned client: one
call answered and cached at USD 0.25, then a call whose eight attempts all fail, which pauses the run. Replies
come from the provider stub in tests/conftest.py, scripted per attempt, and name the requested model and its
pinned provider. Costs are binary-exact.
"""

import csv
import json

import pytest

from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.pinned import ResponseCache, RunPaused
from jsonrag_eval.spend import CostLog

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
GEMMA = "google/gemma-4-31b-it"
GPT_OSS = "openai/gpt-oss-20b"
REPLY_PROVIDER = {DEEPSEEK: "DeepInfra", GEMMA: "Novita", GPT_OSS: "Groq"}
FAILURE_BODY = '{"error": {"message": "Provider returned error"}}'
FIRST = [ChatMessage(role="user", content="Which operation lists the pets?")]
SECOND = [ChatMessage(role="user", content="Which operation creates a pet?")]

CACHE_URL = "https://openrouter.ai/api/v1/chat/completions"
CACHE_BODY = {
    "model": DEEPSEEK,
    "messages": [{"role": "user", "content": "Which operation lists the pets?"}],
    "temperature": 0,
    "seed": 20261109,
    "max_tokens": 1024,
}

DIFFERING_CALLS = [
    pytest.param(DEEPSEEK, SECOND, 1, id="another-question"),
    pytest.param(DEEPSEEK, FIRST, 2, id="a-repeat-of-the-same-question"),
    pytest.param(GEMMA, FIRST, 1, id="the-same-question-to-another-model"),
]

CACHED_CONTENTS = [
    pytest.param("GET /pets", id="plain-answer"),
    pytest.param("", id="empty-answer"),
    pytest.param("列出所有宠物", id="cjk"),
    pytest.param('{"method": "GET", "path": ', id="unparseable-json"),
    pytest.param("GET /pets " * 2000, id="twenty-thousand-characters"),
]

DIFFERING_LOOKUPS = [
    pytest.param(CACHE_URL, CACHE_BODY, 2, id="another-repeat-tag"),
    pytest.param(
        CACHE_URL,
        {**CACHE_BODY, "messages": [{"role": "user", "content": "Which operation creates a pet?"}]},
        1,
        id="another-question-in-the-body",
    ),
    pytest.param(CACHE_URL, {**CACHE_BODY, "model": GEMMA}, 1, id="another-model-in-the-body"),
    pytest.param("https://openrouter.ai/api/v1/embeddings", CACHE_BODY, 1, id="another-endpoint"),
]


def completion_body(content, model, *, cost):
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


def logged_costs(path):
    """The costs the cost log at path holds, in the order they were appended."""
    with path.open(newline="", encoding="utf-8") as log:
        return [float(row["cost_usd"]) for row in csv.DictReader(log, delimiter="\t")]


def pinned_client(tmp_path, provider_stub, model=DEEPSEEK):
    """One run's pinned client: a new factory, cost log and response cache over the test's cost log path and
    cache directory, bound for the stub, with a zero backoff base."""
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


@pytest.fixture
def paused_run(tmp_path, provider_stub):
    """A first run that answered FIRST at USD 0.25 and then paused on SECOND, whose eight attempts all failed:
    nine requests reached the stub."""
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, cost=0.25))
    provider_stub.answer("chat/completions", 503, FAILURE_BODY, times=8)
    chat = pinned_client(tmp_path, provider_stub)
    chat.complete(FIRST)
    with pytest.raises(RunPaused):
        chat.complete(SECOND)


@pytest.fixture
def cache_directory(tmp_path):
    """An empty directory for a response cache."""
    directory = tmp_path / "responses"
    directory.mkdir()
    return directory


def test_rerun_after_a_pause_does_not_resend_a_call_cached_before_it(paused_run, tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub)
    answer = chat.complete(FIRST)
    assert (answer, len(provider_stub.received)) == ("GET /pets", 9)


def test_rerun_after_a_pause_logs_no_cost_for_a_call_cached_before_it(paused_run, tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub)
    chat.complete(FIRST)
    assert logged_costs(tmp_path / "costs.tsv") == pytest.approx([0.25])


def test_rerun_after_a_pause_sends_the_call_that_paused_it(paused_run, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("POST /pets", DEEPSEEK, cost=0.5))
    chat = pinned_client(tmp_path, provider_stub)
    answer = chat.complete(SECOND)
    assert (answer, len(provider_stub.received)) == ("POST /pets", 10)


def test_rerun_after_a_pause_logs_only_the_cost_of_the_new_call(paused_run, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("POST /pets", DEEPSEEK, cost=0.5))
    chat = pinned_client(tmp_path, provider_stub)
    chat.complete(SECOND)
    assert logged_costs(tmp_path / "costs.tsv") == pytest.approx([0.25, 0.5])


def test_identical_call_in_a_new_run_is_answered_from_the_cache(tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, cost=0.25))
    pinned_client(tmp_path, provider_stub).complete(FIRST)
    chat = pinned_client(tmp_path, provider_stub)
    answer = chat.complete(FIRST)
    assert (answer, len(provider_stub.received)) == ("GET /pets", 1)


@pytest.mark.parametrize(("model", "messages", "repeat"), DIFFERING_CALLS)
def test_pinned_call_that_differs_from_a_cached_one_is_sent(model, messages, repeat, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, cost=0.25))
    pinned_client(tmp_path, provider_stub).complete(FIRST, repeat=1)
    provider_stub.answer("chat/completions", 200, completion_body("POST /pets", model, cost=0.25))
    chat = pinned_client(tmp_path, provider_stub, model)
    answer = chat.complete(messages, repeat=repeat)
    assert (answer, len(provider_stub.received)) == ("POST /pets", 2)


@pytest.mark.parametrize("content", CACHED_CONTENTS)
def test_response_cache_returns_a_reply_put_by_an_earlier_run(content, cache_directory):
    ResponseCache(cache_directory).put(CACHE_URL, CACHE_BODY, 1, content)
    assert ResponseCache(cache_directory).get(CACHE_URL, CACHE_BODY, 1) == content


@pytest.mark.parametrize(("url", "body", "repeat"), DIFFERING_LOOKUPS)
def test_response_cache_misses_a_request_that_differs(url, body, repeat, cache_directory):
    cache = ResponseCache(cache_directory)
    cache.put(CACHE_URL, CACHE_BODY, 1, "GET /pets")
    assert cache.get(url, body, repeat) is None


def test_response_cache_returns_none_for_a_request_never_put(cache_directory):
    assert ResponseCache(cache_directory).get(CACHE_URL, CACHE_BODY, 1) is None
