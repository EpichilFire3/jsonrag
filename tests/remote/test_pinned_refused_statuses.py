"""A pinned stage 2b call answered with a status outside the transient list fails at once
(.spec/p2-assembly-card.md, Addendum 2 Failure 53, the client half; ticket #72 criterion 1). Only transport
errors, statuses 408, 409, 425, 429 and 5xx, and error payloads are retried; any other error status fails the
call at once with the provider's own message, and no second request is sent. Retrying every error status was
rejected because a refusal would surface only after eight attempts.

The refusal is a ProviderError carrying the status and the provider's body whole, and it is not
RetriesExhausted, which names a transient failure that used all its attempts (ledger ruling 4). The statuses
below are the 4xx a provider sends for a refused call and the nearest neighbours of each member of the
transient list: 407 and 410 around 408 and 409, 424 and 426 around 425, 428 and 431 around 429 (430 is
unassigned, ruling 3), and 499 just below 5xx.

Answers come from the provider stub in tests/conftest.py. The clock is the external boundary for "at once":
jsonrag.remote waits through its time module, which a test replaces to record each wait, so nothing waits.
"""

import json

import pytest

from jsonrag import remote
from jsonrag.remote import ProviderError, RetriesExhausted
from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.pinned import ResponseCache
from jsonrag_eval.spend import CostLog

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
QUESTION = [ChatMessage(role="user", content="Which operation lists the pets?")]
JSON = "application/json"
HTML = "text/html"
TRANSIENT_BODY = '{"error": {"message": "Provider returned error", "code": 503}}'
NOT_FOUND_BODY = '{"error": {"message": "No endpoints found matching your data policy", "code": 404}}'
BLOCKED_PAGE = "<html><body><h1>403 Forbidden</h1><p>Request blocked.</p></body></html>"

REFUSED_STATUSES = [
    pytest.param(400, '{"error": {"message": "Invalid request: max_tokens", "code": 400}}', JSON, id="400-bad-request"),
    pytest.param(401, '{"error": {"message": "No auth credentials found", "code": 401}}', JSON, id="401-unauthorized"),
    pytest.param(402, '{"error": {"message": "Insufficient credits", "code": 402}}', JSON, id="402-payment-required"),
    pytest.param(403, BLOCKED_PAGE, HTML, id="403-forbidden-html-page"),
    pytest.param(404, NOT_FOUND_BODY, JSON, id="404-not-found"),
    pytest.param(407, '{"error": {"message": "Proxy authentication required", "code": 407}}', JSON, id="407-below-408"),
    pytest.param(410, '{"error": {"message": "Model is no longer available", "code": 410}}', JSON, id="410-above-409"),
    pytest.param(422, '{"error": {"message": "Unprocessable request", "code": 422}}', JSON, id="422-unprocessable"),
    pytest.param(424, '{"error": {"message": "Failed dependency", "code": 424}}', JSON, id="424-below-425"),
    pytest.param(426, '{"error": {"message": "Upgrade required", "code": 426}}', JSON, id="426-above-425"),
    pytest.param(428, '{"error": {"message": "Precondition required", "code": 428}}', JSON, id="428-below-429"),
    pytest.param(
        431, '{"error": {"message": "Request header fields too large", "code": 431}}', JSON, id="431-above-429"
    ),
    pytest.param(451, '{"error": {"message": "Unavailable for legal reasons", "code": 451}}', JSON, id="451-legal"),
    pytest.param(499, '{"error": {"message": "Client closed request", "code": 499}}', JSON, id="499-below-5xx"),
]


def completion_body(content, *, cost=0.125):
    """A whole OpenRouter chat completion from DeepSeek's pinned endpoint, answering with content."""
    payload = {
        "id": "gen-1763510400-stub",
        "provider": "DeepInfra",
        "model": DEEPSEEK,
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


def pinned_client(tmp_path, base_url, *, backoff=0.0):
    """A pinned DeepSeek client the client factory builds for an open workload, bound for base_url."""
    cache_directory = tmp_path / "responses"
    cache_directory.mkdir(exist_ok=True)
    factory = ClientFactory(OPEN_WORKLOAD, CostLog(tmp_path / "costs.tsv", hard_cap=3.0))
    return factory.pinned_llm(
        api_key=API_KEY, model=DEEPSEEK, cache=ResponseCache(cache_directory), base_url=base_url, backoff=backoff
    )


@pytest.fixture
def recorded_waits(monkeypatch):
    """The waits jsonrag.remote asks for, in order, with the jitter draw fixed at 1.0."""
    waits = []
    monkeypatch.setattr(remote.time, "sleep", waits.append)
    monkeypatch.setattr(remote.random, "uniform", lambda low, high: 1.0)
    return waits


@pytest.mark.parametrize(("status", "body", "content_type"), REFUSED_STATUSES)
def test_pinned_call_refused_with_a_non_transient_status_raises_its_status_and_body(
    status, body, content_type, tmp_path, provider_stub
):
    provider_stub.answer("chat/completions", status, body, content_type=content_type)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets"))
    chat = pinned_client(tmp_path, provider_stub.base_url)
    with pytest.raises(ProviderError) as raised:
        chat.complete(QUESTION)
    assert (raised.value.status, raised.value.body, isinstance(raised.value, RetriesExhausted)) == (
        status,
        body,
        False,
    )


@pytest.mark.parametrize(("status", "body", "content_type"), REFUSED_STATUSES)
def test_pinned_call_refused_with_a_non_transient_status_sends_no_second_request(
    status, body, content_type, tmp_path, provider_stub
):
    provider_stub.answer("chat/completions", status, body, content_type=content_type)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets"))
    chat = pinned_client(tmp_path, provider_stub.base_url)
    with pytest.raises(ProviderError):
        chat.complete(QUESTION)
    assert len(provider_stub.received) == 1


@pytest.mark.parametrize(("status", "body", "content_type"), REFUSED_STATUSES)
def test_pinned_call_refused_with_a_non_transient_status_does_not_wait(
    status, body, content_type, recorded_waits, tmp_path, provider_stub
):
    provider_stub.answer("chat/completions", status, body, content_type=content_type)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets"))
    chat = pinned_client(tmp_path, provider_stub.base_url, backoff=15.0)
    with pytest.raises(ProviderError):
        chat.complete(QUESTION)
    assert recorded_waits == []


def test_pinned_call_stops_at_a_404_that_follows_a_transient_failure(tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 503, TRANSIENT_BODY)
    provider_stub.answer("chat/completions", 404, NOT_FOUND_BODY)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets"))
    chat = pinned_client(tmp_path, provider_stub.base_url)
    with pytest.raises(ProviderError) as raised:
        chat.complete(QUESTION)
    assert (raised.value.status, raised.value.body, len(provider_stub.received)) == (404, NOT_FOUND_BODY, 2)
