"""Each attempt of a pinned call has a wall-clock deadline (.spec/p2-assembly-card.md, Addendum 8 requirement 71,
Failure 39; implementer ruling: an attempt past its deadline is a transport error, retried, and after 8 attempts the
run pauses).

A reply that trickles in cannot hold an attempt open without end. The trickling reply here comes from the shared
loopback wire-fault endpoint (tests/wire_faults.py, built through the `faulty_endpoint` fixture): it answers 200 with a
body declared far longer than it will ever send and keeps sending a few bytes at a time until the client hangs up, so
no socket read ever waits long enough to time out and only the attempt's deadline can end the attempt. The deadline is
jsonrag_eval.pinned.ATTEMPT_DEADLINE_SECONDS, 300 seconds in a run; each test sets it to a tenth of a second so a cut
attempt ends at once. Every client has a zero backoff base, so no test waits between attempts.
"""

import json

import pytest
from wire_faults import read_request, reply, send

from jsonrag_eval import pinned
from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.pinned import ResponseCache, RunPaused
from jsonrag_eval.spend import CostLog

pytestmark = pytest.mark.usefixtures("refuse_off_loopback")

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
QUESTION = [ChatMessage(role="user", content="Which operation lists the pets?")]
SHORT_DEADLINE = 0.1
# Requirement 39: a call that fails on every attempt makes 8 of them.
ATTEMPTS = 8
TRICKLE_HEAD = (
    b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 1000000000000\r\nConnection: close\r\n\r\n"
)
GOOD_BODY = json.dumps(
    {
        "id": "gen-1763510400-stub",
        "provider": "DeepInfra",
        "model": DEEPSEEK,
        "object": "chat.completion",
        "created": 1763510400,
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "GET /pets"}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15, "cost": 0.125},
    }
).encode()
GOOD = send(reply(200, GOOD_BODY))


def trickle_forever(connection):
    """Answer 200 with a body declared a terabyte long, then send it a few spaces at a time until the client hangs up."""
    read_request(connection)
    connection.sendall(TRICKLE_HEAD)
    while True:
        connection.sendall(b"    ")


def build_pinned_client(tmp_path, base_url):
    """A pinned DeepSeek client the client factory builds for an open workload, bound for base_url, with a zero backoff
    base."""
    cache_directory = tmp_path / "responses"
    cache_directory.mkdir(exist_ok=True)
    factory = ClientFactory(OPEN_WORKLOAD, CostLog(tmp_path / "costs.tsv", hard_cap=3.0))
    return factory.pinned_llm(
        api_key=API_KEY, model=DEEPSEEK, cache=ResponseCache(cache_directory), base_url=base_url, backoff=0.0
    )


@pytest.fixture
def shorten_attempt_deadline(monkeypatch):
    """Set the attempt deadline to SHORT_DEADLINE seconds for one test."""
    monkeypatch.setattr(pinned, "ATTEMPT_DEADLINE_SECONDS", SHORT_DEADLINE)


@pytest.mark.usefixtures("shorten_attempt_deadline")
def test_trickled_reply_is_cut_at_the_attempt_deadline_and_retried(tmp_path, faulty_endpoint):
    endpoint = faulty_endpoint(trickle_forever, GOOD)
    answer = build_pinned_client(tmp_path, endpoint.base_url).call(QUESTION)
    assert (answer.content, endpoint.attempts) == ("GET /pets", 2)


@pytest.mark.usefixtures("shorten_attempt_deadline")
def test_trickled_reply_on_every_attempt_pauses_the_run(tmp_path, faulty_endpoint):
    endpoint = faulty_endpoint(*[trickle_forever] * ATTEMPTS, GOOD)
    chat = build_pinned_client(tmp_path, endpoint.base_url)
    with pytest.raises(RunPaused):
        chat.call(QUESTION)
    assert endpoint.attempts == ATTEMPTS
