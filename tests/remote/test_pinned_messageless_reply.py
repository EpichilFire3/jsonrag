"""A 200 reply whose first choice carries no message is an error payload (.spec/p2-assembly-card.md,
Addendum 2 Failure 54; ticket #72 criterion 3). It is retried under requirement 35, for up to 8 attempts,
and the cost of each billed attempt is logged exactly once, so these attempts count toward the spend cap
(the orchestrator's ruling reads criterion 3's "at most once" as requirement 54's "exactly once").

"Carries no message" is the first choice's message key absent or null (ledger ruling 6); an empty message
object and an empty choices list are not settled by the spec and are not cases here. Each message-less
reply is billed: it carries usage.cost, as a provider that charged for the attempt sends it.

Answers come from the provider stub in tests/conftest.py, scripted per attempt, and the cost log is read
back as the tab-separated file it is published as, by its header's columns. Costs are binary-exact.
Every client is built with a zero backoff base, so no test waits.
"""

import csv
import json

import pytest

from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.pinned import ResponseCache, RunPaused
from jsonrag_eval.spend import CostLog, SpendCapReached

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
HARD_CAP = 3.0
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
QUESTION = [ChatMessage(role="user", content="Which operation lists the pets?")]
USAGE = {"prompt_tokens": 12, "completion_tokens": 0, "total_tokens": 12}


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


def messageless_body(choice, *, cost):
    """A whole, billed OpenRouter chat completion from DeepSeek's pinned endpoint whose first choice is choice."""
    payload = {
        "id": "gen-1763510400-stub",
        "provider": "DeepInfra",
        "model": DEEPSEEK,
        "object": "chat.completion",
        "created": 1763510400,
        "choices": [choice],
        "usage": {**USAGE, "cost": cost},
    }
    return json.dumps(payload)


MESSAGELESS_CHOICES = [
    pytest.param({"index": 0, "finish_reason": "stop"}, id="message-key-absent"),
    pytest.param({"index": 0, "finish_reason": "stop", "message": None}, id="message-null"),
]


def read_cost_log(path):
    """The rows of the cost log at path, in the order they were appended."""
    with path.open(newline="", encoding="utf-8") as log:
        return list(csv.DictReader(log, delimiter="\t"))


def pinned_client(tmp_path, provider_stub, cost_log):
    """A pinned DeepSeek client the client factory builds for an open workload over cost_log, bound for the
    stub, with a zero backoff base."""
    cache_directory = tmp_path / "responses"
    cache_directory.mkdir(exist_ok=True)
    factory = ClientFactory(OPEN_WORKLOAD, cost_log)
    return factory.pinned_llm(
        api_key=API_KEY,
        model=DEEPSEEK,
        cache=ResponseCache(cache_directory),
        base_url=provider_stub.base_url,
        backoff=0.0,
    )


@pytest.mark.parametrize("choice", MESSAGELESS_CHOICES)
def test_pinned_call_retries_a_messageless_200_and_returns_the_next_reply(choice, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, messageless_body(choice, cost=0.25))
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets"))
    chat = pinned_client(tmp_path, provider_stub, CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP))
    answer = chat.complete(QUESTION)
    assert (answer.content, len(provider_stub.received)) == ("GET /pets", 2)


@pytest.mark.parametrize("choice", MESSAGELESS_CHOICES[:1])
def test_pinned_call_answered_messageless_eight_times_pauses_after_the_eighth_request(choice, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, messageless_body(choice, cost=0.125), times=8)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets"))
    chat = pinned_client(tmp_path, provider_stub, CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP))
    with pytest.raises(RunPaused):
        chat.complete(QUESTION)
    assert len(provider_stub.received) == 8


@pytest.mark.parametrize("choice", MESSAGELESS_CHOICES[:1])
def test_pinned_call_logs_the_cost_of_a_billed_messageless_attempt_once(choice, tmp_path, provider_stub):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer("chat/completions", 200, messageless_body(choice, cost=0.25))
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", cost=0.125))
    chat = pinned_client(tmp_path, provider_stub, CostLog(log_path, hard_cap=HARD_CAP))
    chat.complete(QUESTION)
    assert [float(row["cost_usd"]) for row in read_cost_log(log_path)] == pytest.approx([0.25, 0.125])


@pytest.mark.parametrize("choice", MESSAGELESS_CHOICES[:1])
def test_pinned_call_paused_after_eight_billed_messageless_attempts_logs_eight_costs(choice, tmp_path, provider_stub):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer("chat/completions", 200, messageless_body(choice, cost=0.125), times=8)
    chat = pinned_client(tmp_path, provider_stub, CostLog(log_path, hard_cap=HARD_CAP))
    with pytest.raises(RunPaused):
        chat.complete(QUESTION)
    assert [float(row["cost_usd"]) for row in read_cost_log(log_path)] == pytest.approx([0.125] * 8)


@pytest.mark.parametrize("choice", MESSAGELESS_CHOICES[:1])
def test_messageless_attempt_that_brings_logged_cost_to_the_cap_stops_the_call_before_another_request(
    choice, tmp_path, provider_stub
):
    cost_log = CostLog(tmp_path / "costs.tsv", hard_cap=HARD_CAP)
    cost_log.append(2.75, False, model=DEEPSEEK, provider="DeepInfra")
    provider_stub.answer("chat/completions", 200, messageless_body(choice, cost=0.25))
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", cost=0.125))
    chat = pinned_client(tmp_path, provider_stub, cost_log)
    with pytest.raises(SpendCapReached):
        chat.complete(QUESTION)
    assert len(provider_stub.received) == 1
