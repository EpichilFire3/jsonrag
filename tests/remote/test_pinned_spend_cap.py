"""The spend cap and cost log of stage 2b's pinned calls (.spec/p2-assembly-card.md, Failure 38, Addendum 1
Failure 45 and Technical constraints; ticket #64 criterion 7). When logged cost reaches USD 3.00, the run stops
before the next call starts; the cost log records the model and provider of every paid call; a resumed run
continues with what remained of the cap.

Spend already logged is arranged through the cost log's own append, and a rerun is a new cost log over the
same file, which continues it. The cap of USD 3.00 is passed to the cost log by each test, as the run passes
it (ledger ruling 7); whether the call whose own cost reaches the cap returns or stops is not asserted (ruling
8). Replies come from the provider stub in tests/conftest.py, name the requested model and the provider
OpenRouter reports for its pinned endpoint (ruling 6), and the cost log is read back as the tab-separated file
it is published as, by its header's columns. Costs are binary-exact where a sum is compared.

The cost log shows which deployment was paid for (spec Technical constraints: "The cost log records model and
provider for every paid call ... Rules out: a cost log that cannot show which deployment was paid for."), so
one case scripts a reply that reports a model and provider other than the pin's, and the row must name those.
"""

import csv
import json

import pytest

from jsonrag_eval.clients import ChatMessage, ClientFactory
from jsonrag_eval.pinned import ResponseCache
from jsonrag_eval.spend import CostLog, SpendCapReached

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
HARD_CAP = 3.0
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
GEMMA = "google/gemma-4-31b-it"
GPT_OSS = "openai/gpt-oss-20b"
REPLY_PROVIDER = {DEEPSEEK: "DeepInfra", GEMMA: "Novita", GPT_OSS: "Groq"}
# What a reply to a DeepSeek call reports when another deployment served it: neither the pin's model id nor
# any pinned provider.
SERVED_MODEL = "deepseek/deepseek-v4.1-flash-20261101"
SERVED_PROVIDER = "Chutes"
QUESTION = [ChatMessage(role="user", content="Which operation lists the pets?")]
FAILURE_BODY = '{"error": {"message": "Provider returned error"}}'

CAP_REACHED = [
    pytest.param(3.0, (3.0, 3.0), id="logged-total-at-the-cap"),
    pytest.param(3.25, (3.0, 3.25), id="logged-total-above-the-cap"),
]

LOGGED_AT_OR_ABOVE_THE_CAP = [
    pytest.param(3.0, id="logged-total-at-the-cap"),
    pytest.param(3.25, id="logged-total-above-the-cap"),
]

PINS = [
    pytest.param(DEEPSEEK, "deepinfra", id="deepseek-on-deepinfra"),
    pytest.param(GEMMA, "novita", id="gemma-on-novita"),
    pytest.param(GPT_OSS, "groq", id="gpt-oss-on-groq"),
]


def completion_body(content, model, *, cost):
    """A whole OpenRouter chat completion from the model's pinned endpoint, answering with content."""
    return served_completion_body(content, model, REPLY_PROVIDER[model], cost=cost)


def served_completion_body(content, model, provider, *, cost):
    """A whole OpenRouter chat completion answering with content, reporting model and provider as the ones
    that served it."""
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
        "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15, "cost": cost},
    }
    return json.dumps(payload)


def read_cost_log(path):
    """The rows of the cost log at path, in the order they were appended."""
    with path.open(newline="", encoding="utf-8") as log:
        return list(csv.DictReader(log, delimiter="\t"))


def cost_log_with_spend(path, logged):
    """A cost log at path, capped at USD 3.00, that already holds one paid DeepSeek call of logged dollars.
    The append that brings the logged total to the cap writes its row and then raises SpendCapReached
    (tests/remote/test_spend_control.py), so that stop is the arrangement here, not the behaviour under test."""
    log = CostLog(path, hard_cap=HARD_CAP)
    try:
        log.append(logged, False, model=DEEPSEEK, provider="DeepInfra")
    except SpendCapReached:
        return log
    return log


def pinned_client(tmp_path, provider_stub, cost_log, model=DEEPSEEK):
    """A pinned client the client factory builds for an open workload over cost_log, bound for the stub,
    with a zero backoff base."""
    cache_directory = tmp_path / "responses"
    cache_directory.mkdir(exist_ok=True)
    factory = ClientFactory(OPEN_WORKLOAD, cost_log)
    return factory.pinned_llm(
        api_key=API_KEY,
        model=model,
        cache=ResponseCache(cache_directory),
        base_url=provider_stub.base_url,
        backoff=0.0,
    )


@pytest.mark.parametrize(("logged", "reported"), CAP_REACHED)
def test_pinned_call_after_logged_cost_reaches_the_cap_raises_spend_cap_reached(
    logged, reported, tmp_path, provider_stub
):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, cost=0.125))
    chat = pinned_client(tmp_path, provider_stub, cost_log_with_spend(tmp_path / "costs.tsv", logged))
    with pytest.raises(SpendCapReached) as stop:
        chat.complete(QUESTION)
    assert (stop.value.cap, stop.value.logged) == pytest.approx(reported)


@pytest.mark.parametrize("logged", LOGGED_AT_OR_ABOVE_THE_CAP)
def test_pinned_call_after_logged_cost_reaches_the_cap_sends_nothing(logged, tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, cost=0.125))
    chat = pinned_client(tmp_path, provider_stub, cost_log_with_spend(tmp_path / "costs.tsv", logged))
    with pytest.raises(SpendCapReached):
        chat.complete(QUESTION)
    assert provider_stub.received == []


def test_pinned_call_one_cent_below_the_cap_is_sent(tmp_path, provider_stub):
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, cost=0.0078125))
    chat = pinned_client(tmp_path, provider_stub, cost_log_with_spend(tmp_path / "costs.tsv", 2.99))
    answer = chat.complete(QUESTION)
    assert (answer.content, len(provider_stub.received)) == ("GET /pets", 1)


def test_rerun_continues_the_spend_cap_from_the_existing_cost_log(tmp_path, provider_stub):
    log_path = tmp_path / "costs.tsv"
    cost_log_with_spend(log_path, 3.0)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, cost=0.125))
    chat = pinned_client(tmp_path, provider_stub, CostLog(log_path, hard_cap=HARD_CAP))
    with pytest.raises(SpendCapReached) as stop:
        chat.complete(QUESTION)
    assert stop.value.logged == pytest.approx(3.0)


@pytest.mark.parametrize(("model", "provider_name"), PINS)
def test_paid_pinned_call_logs_its_model_and_provider(model, provider_name, tmp_path, provider_stub):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", model, cost=0.125))
    chat = pinned_client(tmp_path, provider_stub, CostLog(log_path, hard_cap=HARD_CAP), model)
    chat.complete(QUESTION)
    logged = [(row["model"], provider_name in row["provider"].lower()) for row in read_cost_log(log_path)]
    assert logged == [(model, True)]


def test_paid_pinned_call_logs_the_model_and_provider_its_reply_reports(tmp_path, provider_stub):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer(
        "chat/completions", 200, served_completion_body("GET /pets", SERVED_MODEL, SERVED_PROVIDER, cost=0.125)
    )
    chat = pinned_client(tmp_path, provider_stub, CostLog(log_path, hard_cap=HARD_CAP))
    chat.complete(QUESTION)
    logged = [(row["model"], row["provider"]) for row in read_cost_log(log_path)]
    assert logged == [(SERVED_MODEL, SERVED_PROVIDER)]


def test_retried_pinned_call_logs_one_paid_row(tmp_path, provider_stub):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer("chat/completions", 503, FAILURE_BODY, times=2)
    provider_stub.answer("chat/completions", 200, completion_body("GET /pets", DEEPSEEK, cost=0.125))
    chat = pinned_client(tmp_path, provider_stub, CostLog(log_path, hard_cap=HARD_CAP))
    chat.complete(QUESTION)
    assert [float(row["cost_usd"]) for row in read_cost_log(log_path)] == pytest.approx([0.125])
