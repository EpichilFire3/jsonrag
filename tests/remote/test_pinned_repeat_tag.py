"""The A/A repeat's own cache key (.spec/p2-assembly-card.md, Addendum 2 requirement 52; Addendum 1 requirement 45).

The A/A repeat never receives the anchor's cached reply: it is sent as its own call, and its reply is stored and looked
up under a key of its own. A resumed run answers the repeat from that key and does not send it again. A pinned client's
call takes a tag that keeps a call repeating another's request apart in the cache; the tag is never sent, so the
repeat's request body is the anchor's byte for byte. The response cache keys each reply by the endpoint, the full
request body and the tag.

A rerun is a new client factory, cost log and response cache over the same cost log path and cache directory, as a
second process would build them. Replies come from the provider stub in tests/conftest.py, scripted per attempt: the
first answers "GET /pets", the second "GET /pets/{petId}", so which reply a call returns shows which key served it.
"""

import json

import pytest

from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.pinned import Completion, ResponseCache
from jsonrag_eval.spend import CostLog

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
QUESTION = [ChatMessage(role="user", content="Which operation lists the pets?")]
REPEAT = "aa-repeat"
ANCHOR_ANSWER = "GET /pets"
REPEAT_ANSWER = "GET /pets/{petId}"

CACHE_URL = "https://openrouter.ai/api/v1/chat/completions"
CACHE_BODY = {
    "model": DEEPSEEK,
    "messages": [{"role": "user", "content": "Which operation lists the pets?"}],
    "temperature": 0,
    "seed": 20261109,
    "max_tokens": 1024,
}
CACHED = Completion(content="GET /pets", model=DEEPSEEK, provider="DeepInfra", usage=None)

TAG_MISMATCHES = [
    pytest.param("", REPEAT, id="put-untagged-looked-up-tagged"),
    pytest.param(REPEAT, "", id="put-tagged-looked-up-untagged"),
    pytest.param(REPEAT, "another-tag", id="put-under-one-tag-looked-up-under-another"),
]


def build_completion_body(content):
    """A whole OpenRouter chat completion from DeepSeek's pinned endpoint, answering with content."""
    payload = {
        "id": "gen-1763510400-stub",
        "provider": "DeepInfra",
        "model": DEEPSEEK,
        "object": "chat.completion",
        "created": 1763510400,
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15, "cost": 0.125},
    }
    return json.dumps(payload)


def build_pinned_client(tmp_path, provider_stub):
    """One run's pinned DeepSeek client: a new factory, cost log and response cache over the test's cost log path and
    cache directory, bound for the stub, with a zero backoff base."""
    cache_directory = tmp_path / "responses"
    cache_directory.mkdir(exist_ok=True)
    factory = ClientFactory(OPEN_WORKLOAD, CostLog(tmp_path / "costs.tsv", hard_cap=3.0))
    return factory.pinned_llm(
        api_key=API_KEY,
        model=DEEPSEEK,
        cache=ResponseCache(cache_directory),
        base_url=provider_stub.base_url,
        backoff=0.0,
    )


@pytest.fixture
def send_anchor_then_repeat(tmp_path, provider_stub):
    """A first run that sent the question untagged, answered ANCHOR_ANSWER, then tagged as the repeat, answered
    REPEAT_ANSWER: two requests reached the stub."""
    provider_stub.answer("chat/completions", 200, build_completion_body(ANCHOR_ANSWER))
    provider_stub.answer("chat/completions", 200, build_completion_body(REPEAT_ANSWER))
    chat = build_pinned_client(tmp_path, provider_stub)
    chat.call(QUESTION)
    return chat.call(QUESTION, tag=REPEAT)


def test_tagged_call_is_sent_although_the_untagged_request_is_cached(send_anchor_then_repeat, provider_stub):
    assert (send_anchor_then_repeat.content, len(provider_stub.received)) == (REPEAT_ANSWER, 2)


@pytest.mark.usefixtures("send_anchor_then_repeat")
def test_tag_is_never_sent(provider_stub):
    anchor, repeat = provider_stub.received
    assert repeat.body == anchor.body


@pytest.mark.usefixtures("send_anchor_then_repeat")
def test_tagged_call_in_a_new_run_is_answered_from_its_own_key(tmp_path, provider_stub):
    answer = build_pinned_client(tmp_path, provider_stub).call(QUESTION, tag=REPEAT)
    assert (answer.content, answer.from_cache, len(provider_stub.received)) == (REPEAT_ANSWER, True, 2)


@pytest.mark.usefixtures("send_anchor_then_repeat")
def test_untagged_call_in_a_new_run_is_answered_from_its_own_key(tmp_path, provider_stub):
    answer = build_pinned_client(tmp_path, provider_stub).call(QUESTION)
    assert (answer.content, answer.from_cache, len(provider_stub.received)) == (ANCHOR_ANSWER, True, 2)


@pytest.mark.parametrize(("put_tag", "looked_up_tag"), TAG_MISMATCHES)
def test_response_cache_misses_a_request_under_another_tag(put_tag, looked_up_tag, tmp_path):
    cache = ResponseCache(tmp_path)
    cache.put(CACHE_URL, CACHE_BODY, CACHED, tag=put_tag)
    assert cache.get(CACHE_URL, CACHE_BODY, tag=looked_up_tag) is None


def test_response_cache_returns_a_reply_put_under_its_tag(tmp_path):
    ResponseCache(tmp_path).put(CACHE_URL, CACHE_BODY, CACHED, tag=REPEAT)
    assert ResponseCache(tmp_path).get(CACHE_URL, CACHE_BODY, tag=REPEAT) == CACHED
