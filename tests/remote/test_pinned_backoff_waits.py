"""The waits between a pinned stage 2b call's attempts (.spec/p2-assembly-card.md, Failure 35, backoff "as
in phase 0"; ticket #72 criterion 4). Phase 0's waits double from the base and stop doubling at 120 seconds;
the 120 s bound is a ceiling, so each wait is the base times 2 ** (k - 1), held at 120 s once that passes it
(ledger ruling 1). A call that fails seven times waits seven times, once before each of attempts 2 to 8.

Every kind of transient failure is retried with that backoff (Failure 35, narrowed by Addendum 2 Failure 53):
transport errors, statuses 408, 409, 425, 429 and 5xx, and error payloads, a 200 whose first choice carries no
message included (Failure 54). A refused status is not retried, so it adds no wait.

The clock is the external boundary here: jsonrag.remote waits through its time module, which is replaced for
one test to record each wait, so no test waits and each wait is a literal. Nothing else is replaced: phase 0's
harness waits "time.sleep(delay); delay = min(delay * 2, 120)" with no random factor, so the pinned waits are
the exact schedule, and a random factor on any wait fails the equality (ledger ruling 2, now the assertion).
Every base below is a power-of-two multiple of 1/8, so each wait is exact in binary floating point and the
schedule is compared with ==. Answers come from the provider stub in tests/conftest.py; transport faults from
the wire-fault endpoint in tests/wire_faults.py, through the `faulty_endpoint` fixture.
"""

import json

import pytest
from wire_faults import drop_after_request, reply, reset_after_request, send

from jsonrag import remote
from jsonrag.remote import ProviderError
from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.pinned import ResponseCache
from jsonrag_eval.spend import CostLog

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
QUESTION = [ChatMessage(role="user", content="Which operation lists the pets?")]
JSON = "application/json"
FAILURE_BODY = '{"error": {"message": "Provider returned error"}}'
NOT_FOUND_BODY = '{"error": {"message": "No endpoints found matching your data policy", "code": 404}}'
ERROR_PAYLOAD = '{"error": {"message": "Provider returned error", "code": 502}}'
MESSAGELESS_200 = json.dumps(
    {
        "id": "gen-1763510400-stub",
        "provider": "DeepInfra",
        "model": DEEPSEEK,
        "object": "chat.completion",
        "created": 1763510400,
        "choices": [{"index": 0, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 0, "total_tokens": 12, "cost": 0.0078125},
    }
)

SEVEN_WAITS = [
    pytest.param(15.0, [15.0, 30.0, 60.0, 120.0, 120.0, 120.0, 120.0], id="base-15-reaches-the-ceiling-at-the-fourth"),
    pytest.param(1.875, [1.875, 3.75, 7.5, 15.0, 30.0, 60.0, 120.0], id="seventh-wait-lands-on-the-ceiling"),
    pytest.param(1.75, [1.75, 3.5, 7.0, 14.0, 28.0, 56.0, 112.0], id="seventh-wait-below-the-ceiling"),
    pytest.param(2.0, [2.0, 4.0, 8.0, 16.0, 32.0, 64.0, 120.0], id="seventh-doubling-to-128-held-at-the-ceiling"),
    pytest.param(120.0, [120.0] * 7, id="base-at-the-ceiling"),
    pytest.param(240.0, [120.0] * 7, id="base-above-the-ceiling-held-at-the-ceiling"),
]

TRANSIENT_ANSWERS = [
    pytest.param(408, FAILURE_BODY, id="408-request-timeout"),
    pytest.param(409, FAILURE_BODY, id="409-conflict"),
    pytest.param(425, FAILURE_BODY, id="425-too-early"),
    pytest.param(429, FAILURE_BODY, id="429-too-many-requests"),
    pytest.param(599, FAILURE_BODY, id="599-top-of-5xx"),
    pytest.param(200, ERROR_PAYLOAD, id="200-error-payload"),
    pytest.param(200, MESSAGELESS_200, id="200-messageless"),
]

TRANSPORT_FAILURES = [
    pytest.param(drop_after_request, id="connection-dropped-before-the-reply"),
    pytest.param(reset_after_request, id="connection-reset-before-the-reply"),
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


GOOD = send(reply(200, completion_body("GET /pets").encode()))


def pinned_client(tmp_path, base_url, backoff):
    """A pinned DeepSeek client the client factory builds for an open workload, bound for base_url, with the
    backoff base given."""
    cache_directory = tmp_path / "responses"
    cache_directory.mkdir(exist_ok=True)
    factory = ClientFactory(OPEN_WORKLOAD, CostLog(tmp_path / "costs.tsv", hard_cap=3.0))
    return factory.pinned_llm(
        api_key=API_KEY, model=DEEPSEEK, cache=ResponseCache(cache_directory), base_url=base_url, backoff=backoff
    )


@pytest.fixture
def recorded_waits(monkeypatch):
    """The waits jsonrag.remote asks for, in order. Only the clock is replaced; the random module is left alone."""
    waits = []
    monkeypatch.setattr(remote.time, "sleep", waits.append)
    return waits


@pytest.mark.parametrize(("backoff", "expected"), SEVEN_WAITS)
def test_pinned_call_failing_seven_times_waits_the_doubling_backoff_held_at_120_seconds(
    backoff, expected, recorded_waits, tmp_path, provider_stub
):
    provider_stub.answer("chat/completions", 503, FAILURE_BODY, times=7)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets"))
    chat = pinned_client(tmp_path, provider_stub.base_url, backoff)
    chat.complete(QUESTION)
    assert recorded_waits == expected


def test_pinned_call_answered_on_the_first_attempt_does_not_wait(recorded_waits, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets"))
    chat = pinned_client(tmp_path, provider_stub.base_url, 15.0)
    chat.complete(QUESTION)
    assert recorded_waits == []


@pytest.mark.parametrize(("status", "body"), TRANSIENT_ANSWERS)
def test_pinned_call_waits_the_doubling_backoff_after_each_transient_answer(
    status, body, recorded_waits, tmp_path, provider_stub
):
    provider_stub.answer("chat/completions", status, body, times=3, content_type=JSON)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets"))
    chat = pinned_client(tmp_path, provider_stub.base_url, 15.0)
    chat.complete(QUESTION)
    assert recorded_waits == [15.0, 30.0, 60.0]


@pytest.mark.parametrize("failure", TRANSPORT_FAILURES)
def test_pinned_call_waits_the_doubling_backoff_after_each_transport_failure(
    failure, recorded_waits, tmp_path, faulty_endpoint
):
    endpoint = faulty_endpoint(failure, failure, failure, GOOD)
    chat = pinned_client(tmp_path, endpoint.base_url, 15.0)
    chat.complete(QUESTION)
    assert recorded_waits == [15.0, 30.0, 60.0]


def test_pinned_call_refused_after_one_transient_failure_waits_once(recorded_waits, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 503, FAILURE_BODY)
    provider_stub.answer("chat/completions", 404, NOT_FOUND_BODY)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets"))
    chat = pinned_client(tmp_path, provider_stub.base_url, 15.0)
    with pytest.raises(ProviderError):
        chat.complete(QUESTION)
    assert recorded_waits == [15.0]
