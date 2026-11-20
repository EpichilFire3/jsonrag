"""A pinned call's whole record (.spec/p2-assembly-card.md, Addendum 1 requirement 45, Addendum 5 requirement 64,
Addendum 8 requirement 71; implementer ruling D7, tested as the code's documented contract).

A pinned client's call returns the call's whole record: the reply's content, model, provider and usage, its finish
reason, when it was sent, how long it took from the first attempt to the reply, how many attempts it used, and whether it
was answered from the cache. A reply answered from the cache keeps the sent call's time, duration and attempts and says
so, so a paused ceiling sample extrapolates from the durations measured when its calls were sent, never from replies the
cache served (requirement 64). For the stall rule the start and the end of every attempt of a call count as progress, a
retried attempt included (requirement 71): the client reports each as it happens through on_attempt.

A rerun is a new client factory, cost log and response cache over the same cost log path and cache directory, as a
second process would build them. Replies come from the provider stub in tests/conftest.py, scripted per attempt; a
503 is a transient failure, retried (requirement 53). Every client has a zero backoff base, so no test waits.
"""

import json

import pytest

from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.pinned import ResponseCache
from jsonrag_eval.spend import CostLog

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
QUESTION = [ChatMessage(role="user", content="Which operation lists the pets?")]
FAILURE_BODY = '{"error": {"message": "Provider returned error", "code": 503}}'

FINISH_REASONS = [
    pytest.param("stop", id="stop"),
    pytest.param("length", id="length-cut-at-max-tokens"),
]


def build_completion_body(content, *, finish_reason="stop"):
    """A whole OpenRouter chat completion from DeepSeek's pinned endpoint, answering with content."""
    payload = {
        "id": "gen-1763510400-stub",
        "provider": "DeepInfra",
        "model": DEEPSEEK,
        "object": "chat.completion",
        "created": 1763510400,
        "choices": [{"index": 0, "finish_reason": finish_reason, "message": {"role": "assistant", "content": content}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15, "cost": 0.125},
    }
    return json.dumps(payload)


def build_pinned_client(tmp_path, provider_stub, on_attempt=None):
    """One run's pinned DeepSeek client: a new factory, cost log and response cache over the test's cost log path and
    cache directory, bound for the stub, with a zero backoff base, reporting attempts to on_attempt when given."""
    cache_directory = tmp_path / "responses"
    cache_directory.mkdir(exist_ok=True)
    factory = ClientFactory(OPEN_WORKLOAD, CostLog(tmp_path / "costs.tsv", hard_cap=3.0))
    reporting = {"on_attempt": on_attempt} if on_attempt is not None else {}
    return factory.pinned_llm(
        api_key=API_KEY,
        model=DEEPSEEK,
        cache=ResponseCache(cache_directory),
        base_url=provider_stub.base_url,
        backoff=0.0,
        **reporting,
    )


def answer_on_the_third_attempt(provider_stub):
    """Script two 503s and then a reply."""
    provider_stub.answer("chat/completions", 503, FAILURE_BODY, times=2)
    provider_stub.answer("chat/completions", 200, build_completion_body("GET /pets"))


@pytest.mark.parametrize("finish_reason", FINISH_REASONS)
def test_pinned_call_returns_the_finish_reason_its_reply_reports(finish_reason, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, build_completion_body("GET /pets", finish_reason=finish_reason))
    answer = build_pinned_client(tmp_path, provider_stub).call(QUESTION)
    assert answer.finish_reason == finish_reason


def test_pinned_call_records_the_attempts_it_used(tmp_path, provider_stub):
    answer_on_the_third_attempt(provider_stub)
    answer = build_pinned_client(tmp_path, provider_stub).call(QUESTION)
    assert answer.attempts == 3


def test_pinned_call_sent_now_is_not_from_the_cache(tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, build_completion_body("GET /pets"))
    answer = build_pinned_client(tmp_path, provider_stub).call(QUESTION)
    assert answer.from_cache is False


def test_call_answered_from_the_cache_keeps_the_sent_calls_record(tmp_path, provider_stub):
    answer_on_the_third_attempt(provider_stub)
    sent = build_pinned_client(tmp_path, provider_stub).call(QUESTION)
    cached = build_pinned_client(tmp_path, provider_stub).call(QUESTION)
    assert (cached.sent_at, cached.duration_seconds, cached.attempts, cached.from_cache) == (
        sent.sent_at,
        sent.duration_seconds,
        3,
        True,
    )


def test_pinned_call_reports_each_attempt_as_it_starts_and_ends(tmp_path, provider_stub):
    answer_on_the_third_attempt(provider_stub)
    reported = []
    build_pinned_client(tmp_path, provider_stub, on_attempt=reported.append).call(QUESTION)
    # Three attempts, each reported as it starts and as it ends.
    assert len(reported) == 6
