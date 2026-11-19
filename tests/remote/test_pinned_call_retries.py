"""Which answers a pinned stage 2b call retries, how many attempts it makes, and when the run pauses
(.spec/p2-assembly-card.md, Failure 35 and 39; ticket #64 criteria 4 to 6). A model reply that arrives is
never retried, whatever it contains. A transport error, an error status or an error payload is not a reply:
it is retried for up to 8 attempts and is never scored as a miss. A call that uses all 8 attempts, or a pinned
provider that is down, pauses the run, and the provider is never switched.

Answers come from the provider stub in tests/conftest.py, scripted per attempt; transport faults on the wire
come from the shared loopback endpoint in tests/wire_faults.py, built through the `faulty_endpoint` fixture,
which misbehaves per connection and counts each connection as one attempt. Every client is built
with a zero backoff base, so no test waits; the backoff schedule is asserted in
tests/remote/test_pinned_backoff_waits.py. Addendum 2 Failure 53 narrows the retried statuses to 408, 409,
425, 429 and 5xx (ticket #72 criterion 2); any other status fails the call at once, which
tests/remote/test_pinned_refused_statuses.py asserts. A 200 that is not JSON carries no model reply and is
retried as a transport error (ruling 5).
"""

import json

import pytest
from wire_faults import closed_port_url, drop_after_request, drop_on_accept, reply, reset_after_request, send

from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.pinned import ResponseCache, RunPaused
from jsonrag_eval.spend import CostLog

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
GEMMA = "google/gemma-4-31b-it"
GPT_OSS = "openai/gpt-oss-20b"
REPLY_PROVIDER = {DEEPSEEK: "DeepInfra", GEMMA: "Novita", GPT_OSS: "Groq"}
QUESTION = [ChatMessage(role="user", content="Which operation lists the pets?")]
FAILURE_BODY = '{"error": {"message": "Provider returned error"}}'
CJK_ANSWER = "列出所有宠物"
LONG_ANSWER = "GET /pets " * 2000

REPLIES_THAT_ARRIVE = [
    pytest.param("GET /pets", "stop", id="plain-answer"),
    pytest.param("", "stop", id="empty-content"),
    pytest.param("   \n\t", "stop", id="whitespace-only"),
    pytest.param('{"method": "GET", "path": ', "stop", id="unparseable-json"),
    pytest.param("null", "stop", id="literal-null"),
    pytest.param(
        '{"error": {"message": "Provider returned error", "code": 502}}',
        "stop",
        id="content-that-reads-like-an-error-payload",
    ),
    pytest.param(CJK_ANSWER, "stop", id="cjk"),
    pytest.param(LONG_ANSWER, "stop", id="twenty-thousand-characters"),
    pytest.param("GET /pe", "length", id="cut-at-max-tokens"),
]

REPLIES_RETURNED_WHOLE = [
    pytest.param("GET /pets", id="plain-answer"),
    pytest.param('{"method": "GET", "path": ', id="unparseable-json"),
    pytest.param('{"error": {"message": "Provider returned error", "code": 502}}', id="error-like-text"),
    pytest.param(CJK_ANSWER, id="cjk"),
    pytest.param(LONG_ANSWER, id="twenty-thousand-characters"),
]

STUB_FAILURES = [
    pytest.param(408, FAILURE_BODY, "application/json", id="408-request-timeout"),
    pytest.param(409, FAILURE_BODY, "application/json", id="409-conflict"),
    pytest.param(425, FAILURE_BODY, "application/json", id="425-too-early"),
    pytest.param(429, FAILURE_BODY, "application/json", id="429-too-many-requests"),
    pytest.param(500, FAILURE_BODY, "application/json", id="500-internal-error"),
    pytest.param(502, FAILURE_BODY, "application/json", id="502-bad-gateway"),
    pytest.param(503, FAILURE_BODY, "application/json", id="503-unavailable"),
    pytest.param(504, FAILURE_BODY, "application/json", id="504-gateway-timeout"),
    pytest.param(599, FAILURE_BODY, "application/json", id="599-top-of-5xx"),
    pytest.param(
        200,
        '{"error": {"message": "Provider returned error", "code": 502}}',
        "application/json",
        id="200-error-payload",
    ),
    pytest.param(
        200,
        '{"error": {"code": 503, "message": "No endpoints available", "metadata": {"provider_name": "DeepInfra"}}}',
        "application/json",
        id="200-error-payload-with-provider-metadata",
    ),
    pytest.param(200, "<html><body><h1>502 Bad Gateway</h1></body></html>", "text/html", id="200-html-gateway-page"),
]

PINS = [
    pytest.param(DEEPSEEK, "deepinfra", id="deepseek-on-deepinfra"),
    pytest.param(GEMMA, "novita", id="gemma-on-novita"),
    pytest.param(GPT_OSS, "groq", id="gpt-oss-on-groq"),
]


def completion_body(content, model, *, cost=0.125, finish_reason="stop"):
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
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15, "cost": cost},
    }
    return json.dumps(payload)


def pinned_client(tmp_path, base_url, model=DEEPSEEK):
    """A pinned client the client factory builds for an open workload, bound for base_url, with a zero
    backoff base."""
    cache_directory = tmp_path / "responses"
    cache_directory.mkdir(exist_ok=True)
    factory = ClientFactory(OPEN_WORKLOAD, CostLog(tmp_path / "costs.tsv", hard_cap=3.0))
    return factory.pinned_llm(
        api_key=API_KEY, model=model, cache=ResponseCache(cache_directory), base_url=base_url, backoff=0.0
    )


# Wire-fault actions for the shared endpoint: one scripted action per connection, each connection one attempt.

GOOD = send(reply(200, completion_body("GET /pets", DEEPSEEK).encode()))
TRUNCATED_200 = send(reply(200, b'{"id": "gen-1763510400-stub", "choi', declared=400))

TRANSPORT_FAILURES = [
    pytest.param(drop_on_accept, id="connection-dropped-on-accept"),
    pytest.param(drop_after_request, id="connection-dropped-before-the-reply"),
    pytest.param(reset_after_request, id="connection-reset-before-the-reply"),
    pytest.param(TRUNCATED_200, id="200-truncated"),
]


@pytest.mark.parametrize(("content", "finish_reason"), REPLIES_THAT_ARRIVE)
def test_pinned_call_sends_a_reply_that_arrives_once(content, finish_reason, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body(content, DEEPSEEK, finish_reason=finish_reason))
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK))
    chat = pinned_client(tmp_path, provider_stub.base_url)
    chat.complete(QUESTION)
    assert len(provider_stub.received) == 1


@pytest.mark.parametrize("content", REPLIES_RETURNED_WHOLE)
def test_pinned_call_returns_the_reply_content_whole(content, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body(content, DEEPSEEK))
    chat = pinned_client(tmp_path, provider_stub.base_url)
    assert chat.complete(QUESTION).content == content


@pytest.mark.parametrize(("status", "body", "content_type"), STUB_FAILURES)
def test_pinned_call_answers_on_the_eighth_attempt_after_seven_failures(
    status, body, content_type, tmp_path, provider_stub
):
    provider_stub.answer("chat/completions", status, body, times=7, content_type=content_type)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK))
    chat = pinned_client(tmp_path, provider_stub.base_url)
    answer = chat.complete(QUESTION)
    assert (answer.content, len(provider_stub.received)) == ("GET /pets", 8)


@pytest.mark.parametrize(("status", "body", "content_type"), STUB_FAILURES)
def test_pinned_call_makes_eight_attempts_in_all_before_it_pauses(status, body, content_type, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", status, body, times=8, content_type=content_type)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK))
    chat = pinned_client(tmp_path, provider_stub.base_url)
    with pytest.raises(RunPaused):
        chat.complete(QUESTION)
    assert len(provider_stub.received) == 8


def test_pinned_call_counts_every_failure_kind_against_the_same_eight_attempts(tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 429, FAILURE_BODY)
    provider_stub.answer("chat/completions", 200, '{"error": {"message": "Provider returned error", "code": 502}}')
    provider_stub.answer("chat/completions", 500, FAILURE_BODY)
    provider_stub.answer("chat/completions", 200, "<html><body>upstream</body></html>", content_type="text/html")
    provider_stub.answer("chat/completions", 503, FAILURE_BODY)
    provider_stub.answer("chat/completions", 408, FAILURE_BODY)
    provider_stub.answer("chat/completions", 502, FAILURE_BODY)
    provider_stub.answer("chat/completions", 425, FAILURE_BODY)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK))
    chat = pinned_client(tmp_path, provider_stub.base_url)
    with pytest.raises(RunPaused):
        chat.complete(QUESTION)
    assert len(provider_stub.received) == 8


@pytest.mark.parametrize("failure", TRANSPORT_FAILURES)
def test_pinned_call_answers_after_two_transport_failures(failure, tmp_path, faulty_endpoint):
    endpoint = faulty_endpoint(failure, failure, GOOD)
    chat = pinned_client(tmp_path, endpoint.base_url)
    answer = chat.complete(QUESTION)
    assert (answer.content, endpoint.attempts) == ("GET /pets", 3)


@pytest.mark.parametrize("failure", TRANSPORT_FAILURES)
def test_pinned_call_pauses_after_eight_transport_failures(failure, tmp_path, faulty_endpoint):
    endpoint = faulty_endpoint(*[failure] * 8, GOOD)
    chat = pinned_client(tmp_path, endpoint.base_url)
    with pytest.raises(RunPaused):
        chat.complete(QUESTION)
    assert endpoint.attempts == 8


@pytest.mark.parametrize(("model", "provider_name"), PINS)
def test_pinned_call_that_uses_all_eight_attempts_raises_run_paused_naming_its_pin(
    model, provider_name, tmp_path, provider_stub
):
    provider_stub.answer("chat/completions", 503, FAILURE_BODY, times=8)
    chat = pinned_client(tmp_path, provider_stub.base_url, model)
    with pytest.raises(RunPaused) as paused:
        chat.complete(QUESTION)
    assert (paused.value.model, provider_name in paused.value.provider.lower()) == (model, True)


def test_pinned_call_to_a_provider_that_refuses_connections_raises_run_paused(tmp_path):
    chat = pinned_client(tmp_path, closed_port_url())
    with pytest.raises(RunPaused) as paused:
        chat.complete(QUESTION)
    assert paused.value.model == DEEPSEEK


def test_pinned_call_sends_every_attempt_to_the_same_pin(tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 503, FAILURE_BODY, times=8)
    chat = pinned_client(tmp_path, provider_stub.base_url)
    with pytest.raises(RunPaused):
        chat.complete(QUESTION)
    first = provider_stub.received[0].body
    routed = [(received.body["model"], received.body["provider"]) for received in provider_stub.received]
    assert routed == [(DEEPSEEK, first["provider"])] * 8
