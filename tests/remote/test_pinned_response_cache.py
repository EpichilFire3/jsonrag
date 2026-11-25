"""Resuming a paused stage 2b run from the response cache (.spec/p2-assembly-card.md, Failure 39 and Addendum 1
Failure 45; ticket #64 criterion 6). A pause is a clean stop; rerunning the same command resumes it: calls
already in the response cache are not sent again and cost nothing, so the logged cost rises only by the new
calls. The cache keeps one entry per accepted reply, keyed by the endpoint and the full request body.

A reply names the model and provider that served it (spec Verification: "Every 2b row names the model and
provider that served it"), and a pinned call returns those, whether it was sent now or answered from the cache.
The served-provider cases script a reply that reports a model and provider other than the pin's, so a client
that returned the pin instead would fail them. A pinned call also returns the usage its reply reported (prompt
tokens, completion tokens as its output tokens, reasoning tokens and cost; None where the reply reports none),
and the cache keeps it, so a reply answered from the cache prices as it did when sent (Addendum 8
requirement 72: the dry run's projection prices its largest output).

A rerun is a new client factory, cost log and response cache over the same cost log path and cache directory,
as a second process would build them. The paused first run is arranged through the same pinned client: one
call answered and cached at USD 0.25, then a call whose eight attempts all fail, which pauses the run. Replies
come from the provider stub in tests/conftest.py, scripted per attempt, and name the requested model and its
pinned provider unless a case says otherwise. Costs are binary-exact.

The A/A repeat's own cache key (Addendum 2 requirement 52; Addendum 1 requirement 45): a pinned client's call takes
a tag that keeps a call repeating another's request apart in the cache. The repeat is sent as its own call and stored
under a key of its own; the tag is never sent, so the repeat's request body is the anchor's byte for byte. The key is
the endpoint, the full request body and the tag, and a resumed run answers the repeat from its key.
"""

import json

import pytest

from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.pinned import Completion, ResponseCache, RunPaused, Usage
from jsonrag_eval.spend import CostLog

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
GEMMA = "google/gemma-4-31b-it"
GPT_OSS = "openai/gpt-oss-20b"
REPLY_PROVIDER = {DEEPSEEK: "DeepInfra", GEMMA: "Novita", GPT_OSS: "Groq"}
# What a reply to a DeepSeek call reports when another deployment served it: neither the pin's model id nor
# any pinned provider.
SERVED_MODEL = "deepseek/deepseek-v4.1-flash-20261101"
SERVED_PROVIDER = "Chutes"
REPEAT = "aa-repeat"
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
CACHED = Completion(content="GET /pets", model=DEEPSEEK, provider="DeepInfra", usage=None)
# The usage the stub's reply reports (prompt_tokens 12, completion_tokens 3, cost 0.25, no reasoning details), as a
# pinned call returns it: completion tokens are the output tokens.
REPLY_USAGE = Usage(prompt_tokens=12, output_tokens=3, reasoning_tokens=None, cost=0.25)

DIFFERING_CALLS = [
    pytest.param(DEEPSEEK, SECOND, id="another-question"),
    pytest.param(GEMMA, FIRST, id="the-same-question-to-another-model"),
]

CACHED_COMPLETIONS = [
    pytest.param(Completion(content="GET /pets", model=DEEPSEEK, provider="DeepInfra", usage=None), id="plain-answer"),
    pytest.param(Completion(content="", model=DEEPSEEK, provider="DeepInfra", usage=None), id="empty-answer"),
    pytest.param(Completion(content="列出所有宠物", model=DEEPSEEK, provider="DeepInfra", usage=None), id="cjk"),
    pytest.param(
        Completion(content='{"method": "GET", "path": ', model=DEEPSEEK, provider="DeepInfra", usage=None),
        id="unparseable-json",
    ),
    pytest.param(
        Completion(content="GET /pets " * 2000, model=DEEPSEEK, provider="DeepInfra", usage=None),
        id="twenty-thousand-characters",
    ),
    pytest.param(
        Completion(content="GET /pets", model=SERVED_MODEL, provider=SERVED_PROVIDER, usage=None),
        id="served-by-another-model-and-provider",
    ),
    pytest.param(
        Completion(
            content="GET /pets",
            model=DEEPSEEK,
            provider="DeepInfra",
            usage=Usage(prompt_tokens=412, output_tokens=96, reasoning_tokens=64, cost=0.00015),
        ),
        id="usage-every-figure-reported",
    ),
    pytest.param(
        Completion(
            content="GET /pets",
            model=DEEPSEEK,
            provider="DeepInfra",
            usage=Usage(prompt_tokens=None, output_tokens=None, reasoning_tokens=None, cost=None),
        ),
        id="usage-no-figure-reported",
    ),
]

TAG_MISMATCHES = [
    pytest.param("", REPEAT, id="put-untagged-looked-up-tagged"),
    pytest.param(REPEAT, "", id="put-tagged-looked-up-untagged"),
    pytest.param(REPEAT, "another-tag", id="put-under-one-tag-looked-up-under-another"),
]

DIFFERING_LOOKUPS = [
    pytest.param(
        CACHE_URL,
        {**CACHE_BODY, "messages": [{"role": "user", "content": "Which operation creates a pet?"}]},
        id="another-question-in-the-body",
    ),
    pytest.param(CACHE_URL, {**CACHE_BODY, "model": GEMMA}, id="another-model-in-the-body"),
    pytest.param("https://openrouter.ai/api/v1/embeddings", CACHE_BODY, id="another-endpoint"),
]


def served_completion_body(content, model, provider, *, cost, reasoning_tokens=None):
    """A whole OpenRouter chat completion answering with content, reporting model and provider as the ones
    that served it; its usage names reasoning_tokens in completion_tokens_details when given."""
    usage = {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15, "cost": cost}
    if reasoning_tokens is not None:
        usage["completion_tokens_details"] = {"reasoning_tokens": reasoning_tokens}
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
        "usage": usage,
    }
    return json.dumps(payload)


def completion_body(content, model, *, cost):
    """A whole OpenRouter chat completion from the model's pinned endpoint, answering with content."""
    return served_completion_body(content, model, REPLY_PROVIDER[model], cost=cost)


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
def send_anchor_then_repeat(tmp_path, provider_stub):
    """A first run that sent FIRST untagged, answered "GET /pets", then tagged as the repeat, answered
    "GET /pets/{petId}": two requests reached the stub."""
    for answer in ("GET /pets", "GET /pets/{petId}"):
        provider_stub.answer("chat/completions", 200, completion_body(answer, DEEPSEEK, cost=0.125))
    chat = pinned_client(tmp_path, provider_stub)
    chat.call(FIRST)
    return chat.call(FIRST, tag=REPEAT)


@pytest.fixture
def cache_directory(tmp_path):
    """An empty directory for a response cache."""
    directory = tmp_path / "responses"
    directory.mkdir()
    return directory


def test_rerun_after_a_pause_does_not_resend_a_call_cached_before_it(paused_run, tmp_path, provider_stub):
    chat = pinned_client(tmp_path, provider_stub)
    answer = chat.complete(FIRST)
    assert (answer.content, len(provider_stub.received)) == ("GET /pets", 9)


def test_rerun_after_a_pause_logs_no_cost_for_a_call_cached_before_it(
    paused_run, tmp_path, provider_stub, read_logged_costs
):
    chat = pinned_client(tmp_path, provider_stub)
    chat.complete(FIRST)
    assert read_logged_costs(tmp_path / "costs.tsv") == pytest.approx([0.25])


def test_rerun_after_a_pause_sends_the_call_that_paused_it(paused_run, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("POST /pets", DEEPSEEK, cost=0.5))
    chat = pinned_client(tmp_path, provider_stub)
    answer = chat.complete(SECOND)
    assert (answer.content, len(provider_stub.received)) == ("POST /pets", 10)


def test_rerun_after_a_pause_logs_only_the_cost_of_the_new_call(paused_run, tmp_path, provider_stub, read_logged_costs):
    provider_stub.answer("chat/completions", 200, completion_body("POST /pets", DEEPSEEK, cost=0.5))
    chat = pinned_client(tmp_path, provider_stub)
    chat.complete(SECOND)
    assert read_logged_costs(tmp_path / "costs.tsv") == pytest.approx([0.25, 0.5])


def test_identical_call_in_a_new_run_is_answered_from_the_cache(tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, cost=0.25))
    pinned_client(tmp_path, provider_stub).complete(FIRST)
    chat = pinned_client(tmp_path, provider_stub)
    answer = chat.complete(FIRST)
    assert (answer.content, len(provider_stub.received)) == ("GET /pets", 1)


@pytest.mark.parametrize(("model", "messages"), DIFFERING_CALLS)
def test_pinned_call_that_differs_from_a_cached_one_is_sent(model, messages, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, cost=0.25))
    pinned_client(tmp_path, provider_stub).complete(FIRST)
    provider_stub.answer("chat/completions", 200, completion_body("POST /pets", model, cost=0.25))
    chat = pinned_client(tmp_path, provider_stub, model)
    answer = chat.complete(messages)
    assert (answer.content, len(provider_stub.received)) == ("POST /pets", 2)


def test_pinned_call_returns_the_model_and_provider_its_reply_reports(tmp_path, provider_stub):
    provider_stub.answer(
        "chat/completions", 200, served_completion_body("GET /pets", SERVED_MODEL, SERVED_PROVIDER, cost=0.25)
    )
    chat = pinned_client(tmp_path, provider_stub)
    answer = chat.complete(FIRST)
    assert answer == Completion(content="GET /pets", model=SERVED_MODEL, provider=SERVED_PROVIDER, usage=REPLY_USAGE)


def test_call_answered_from_the_cache_returns_the_model_and_provider_its_reply_reported(tmp_path, provider_stub):
    provider_stub.answer(
        "chat/completions", 200, served_completion_body("GET /pets", SERVED_MODEL, SERVED_PROVIDER, cost=0.25)
    )
    pinned_client(tmp_path, provider_stub).complete(FIRST)
    chat = pinned_client(tmp_path, provider_stub)
    answer = chat.complete(FIRST)
    assert answer == Completion(content="GET /pets", model=SERVED_MODEL, provider=SERVED_PROVIDER, usage=REPLY_USAGE)


def test_call_answered_from_the_cache_returns_the_usage_its_reply_reported(tmp_path, provider_stub):
    provider_stub.answer(
        "chat/completions",
        200,
        served_completion_body("GET /pets", DEEPSEEK, "DeepInfra", cost=0.25, reasoning_tokens=2),
    )
    pinned_client(tmp_path, provider_stub).complete(FIRST)
    chat = pinned_client(tmp_path, provider_stub)
    answer = chat.complete(FIRST)
    assert answer.usage == Usage(prompt_tokens=12, output_tokens=3, reasoning_tokens=2, cost=0.25)


@pytest.mark.parametrize("completion", CACHED_COMPLETIONS)
def test_response_cache_returns_a_reply_put_by_an_earlier_run(completion, cache_directory):
    ResponseCache(cache_directory).put(CACHE_URL, CACHE_BODY, completion)
    assert ResponseCache(cache_directory).get(CACHE_URL, CACHE_BODY) == completion


@pytest.mark.parametrize(("url", "body"), DIFFERING_LOOKUPS)
def test_response_cache_misses_a_request_that_differs(url, body, cache_directory):
    cache = ResponseCache(cache_directory)
    cache.put(CACHE_URL, CACHE_BODY, CACHED)
    assert cache.get(url, body) is None


def test_response_cache_returns_none_for_a_request_never_put(cache_directory):
    assert ResponseCache(cache_directory).get(CACHE_URL, CACHE_BODY) is None


def test_tagged_call_is_sent_although_the_untagged_request_is_cached(send_anchor_then_repeat, provider_stub):
    assert (send_anchor_then_repeat.content, len(provider_stub.received)) == ("GET /pets/{petId}", 2)


@pytest.mark.usefixtures("send_anchor_then_repeat")
def test_tag_is_never_sent(provider_stub):
    anchor, repeat = provider_stub.received
    assert repeat.body == anchor.body


@pytest.mark.usefixtures("send_anchor_then_repeat")
@pytest.mark.parametrize(
    ("tag", "expected"),
    [pytest.param(REPEAT, "GET /pets/{petId}", id="tagged"), pytest.param("", "GET /pets", id="untagged")],
)
def test_call_in_a_new_run_is_answered_from_its_own_key(tag, expected, tmp_path, provider_stub):
    answer = pinned_client(tmp_path, provider_stub).call(FIRST, tag=tag)
    assert (answer.content, answer.from_cache, len(provider_stub.received)) == (expected, True, 2)


@pytest.mark.parametrize(("put_tag", "looked_up_tag"), TAG_MISMATCHES)
def test_response_cache_misses_a_request_under_another_tag(put_tag, looked_up_tag, cache_directory):
    cache = ResponseCache(cache_directory)
    cache.put(CACHE_URL, CACHE_BODY, CACHED, tag=put_tag)
    assert cache.get(CACHE_URL, CACHE_BODY, tag=looked_up_tag) is None


def test_response_cache_returns_a_reply_put_under_its_tag(cache_directory):
    ResponseCache(cache_directory).put(CACHE_URL, CACHE_BODY, CACHED, tag=REPEAT)
    assert ResponseCache(cache_directory).get(CACHE_URL, CACHE_BODY, tag=REPEAT) == CACHED
