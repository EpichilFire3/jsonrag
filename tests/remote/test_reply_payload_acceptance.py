"""What the shared request routine accepts on HTTP 200. The embedder and the credit read name `data` as the
key a good reply must carry with a non-empty value; a reply without it is tried again inside the five
attempts, raises ProviderError when they run out, and is never metered, because the meter runs only on an
accepted reply. A 200 whose body is valid JSON but not an object fails the same way whether or not a key is
named. The chat client names no key and behaves as before on a 200.

Replies come from the provider stub in tests/conftest.py. Embedders are built with a zero backoff base. The
chat client and the credit read take no backoff argument, so their tests run at the routine's own default
backoff, with its sleep stubbed out. Costs are binary-exact, and the cost log is read back as the
tab-separated file it is published as.
"""

import csv
import json

import numpy as np
import pytest

from jsonrag import remote
from jsonrag.remote import HttpEmbedder, ProviderError, ProviderPreferences
from jsonrag_eval.clients import ChatClient, ChatMessage, ClientFactory
from jsonrag_eval.spend import CostLog, ModelMeter

API_KEY = "sk-or-v1-stub"
OPEN_WORKLOAD = "w-guru"
NO_PREFERENCE = ProviderPreferences()
DENY = ProviderPreferences(data_collection="deny")
QUESTION = [ChatMessage(role="user", content="Which operation lists the pets?")]

ERROR_BODY = '{"error": {"message": "Provider returned error", "code": 502}}'
PRICED_USAGE = {"prompt_tokens": 4, "total_tokens": 4, "cost": 0.25}
UNPRICED_USAGE = {"prompt_tokens": 4, "total_tokens": 4}

WITHOUT_PAYLOAD = [
    pytest.param(ERROR_BODY, id="error-body-and-no-data"),
    pytest.param(
        json.dumps({"error": {"message": "Provider returned error"}, "usage": PRICED_USAGE}),
        id="no-data-with-priced-usage",
    ),
    pytest.param(
        json.dumps({"error": {"message": "Provider returned error"}, "usage": UNPRICED_USAGE}),
        id="no-data-with-unpriced-usage",
    ),
    pytest.param(json.dumps({"data": None, "usage": PRICED_USAGE}), id="null-data-with-priced-usage"),
    pytest.param(json.dumps({"data": [], "usage": PRICED_USAGE}), id="empty-data-with-priced-usage"),
]

NOT_AN_OBJECT = [
    pytest.param("null", id="null"),
    pytest.param("[]", id="empty-array"),
    pytest.param('"upstream busy"', id="bare-string"),
]

CREDIT_WITHOUT_PAYLOAD = [
    pytest.param(ERROR_BODY, id="error-body-and-no-data"),
    pytest.param('{"data": null}', id="null-data"),
    pytest.param('{"data": {}}', id="empty-data"),
]


@pytest.fixture(autouse=True)
def no_backoff_wait(monkeypatch):
    """The routine's backoff wait is not what these tests observe, only the attempts it makes: skip the
    sleep, the way the retry-wait tests record it instead of waiting."""
    monkeypatch.setattr(remote.time, "sleep", lambda seconds: None)


def logged_costs(path):
    """The costs the cost log at path holds, in the order they were appended."""
    with path.open(newline="", encoding="utf-8") as log:
        return [float(row["cost_usd"]) for row in csv.DictReader(log, delimiter="\t")]


def metered_embedder(log_path, embedder_arguments):
    """An embedder the client factory builds for an open workload, priced so that any reply reaching the
    meter logs a cost, with a zero backoff base."""
    factory = ClientFactory(OPEN_WORKLOAD, CostLog(log_path, hard_cap=10.0))
    return factory.embedder(
        **embedder_arguments, provider="local", routing=NO_PREFERENCE, price_per_token=0.0625, backoff=0.0
    )


def plain_embedder(embedder_arguments):
    """An unmetered embedder with a zero backoff base."""
    return HttpEmbedder(**embedder_arguments, routing=DENY, backoff=0.0)


def chat_client(llm_arguments):
    """An unmetered chat client bound for the stub."""
    return ChatClient(**llm_arguments, routing=DENY, meter=None)


@pytest.mark.parametrize("body", WITHOUT_PAYLOAD)
def test_metered_embed_makes_five_attempts_on_a_reply_without_its_payload(
    body, tmp_path, provider_stub, embedder_arguments
):
    provider_stub.answer("embeddings", 200, body, times=6)
    embedder = metered_embedder(tmp_path / "costs.tsv", embedder_arguments)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert len(provider_stub.received) == 5


@pytest.mark.parametrize("body", WITHOUT_PAYLOAD)
def test_metered_embed_raises_provider_error_carrying_the_reply_without_its_payload(
    body, tmp_path, provider_stub, embedder_arguments
):
    provider_stub.answer("embeddings", 200, body, times=5)
    embedder = metered_embedder(tmp_path / "costs.tsv", embedder_arguments)
    with pytest.raises(ProviderError) as raised:
        embedder.embed(["list all pets"], "document")
    assert (raised.value.status, body in raised.value.body) == (200, True)


@pytest.mark.parametrize("body", WITHOUT_PAYLOAD)
def test_metered_embed_logs_no_cost_for_a_reply_without_its_payload(
    body, tmp_path, provider_stub, embedder_arguments
):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer("embeddings", 200, body, times=5)
    embedder = metered_embedder(log_path, embedder_arguments)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert logged_costs(log_path) == []


def test_fail_closed_meter_never_sees_a_reply_without_its_payload(tmp_path, provider_stub, embedder_arguments):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer("embeddings", 200, ERROR_BODY, times=5)
    meter = ModelMeter(
        CostLog(log_path, hard_cap=10.0),
        price_per_token=None,
        is_paid=True,
        model=embedder_arguments["model"],
        provider="local",
    )
    embedder = HttpEmbedder(**embedder_arguments, routing=DENY, meter=meter, backoff=0.0)
    with pytest.raises(ProviderError) as raised:
        embedder.embed(["list all pets"], "document")
    assert (raised.value.status, logged_costs(log_path)) == (200, [])


@pytest.mark.parametrize("body", WITHOUT_PAYLOAD)
def test_metered_embed_logs_only_the_accepted_reply_after_payload_failures(
    body, tmp_path, provider_stub, embedder_arguments
):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer("embeddings", 200, body, times=2)
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.5)
    embedder = metered_embedder(log_path, embedder_arguments)
    vectors = embedder.embed(["list all pets"], "document")
    assert (np.asarray(vectors).tolist(), logged_costs(log_path)) == ([[0.0, 1.0]], pytest.approx([0.5]))


@pytest.mark.parametrize("body", NOT_AN_OBJECT)
def test_embed_makes_five_attempts_on_a_200_that_is_not_an_object(body, provider_stub, embedder_arguments):
    provider_stub.answer("embeddings", 200, body, times=6)
    embedder = plain_embedder(embedder_arguments)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert len(provider_stub.received) == 5


@pytest.mark.parametrize("body", NOT_AN_OBJECT)
def test_embed_raises_provider_error_holding_a_200_that_is_not_an_object(body, provider_stub, embedder_arguments):
    provider_stub.answer("embeddings", 200, body, times=5)
    embedder = plain_embedder(embedder_arguments)
    with pytest.raises(ProviderError) as raised:
        embedder.embed(["list all pets"], "document")
    assert (raised.value.status, body in raised.value.body) == (200, True)


@pytest.mark.parametrize("body", NOT_AN_OBJECT)
def test_embed_returns_the_vectors_after_a_200_that_is_not_an_object(body, provider_stub, embedder_arguments):
    provider_stub.answer("embeddings", 200, body, times=2)
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.0001)
    vectors = plain_embedder(embedder_arguments).embed(["list all pets"], "document")
    assert (np.asarray(vectors).tolist(), len(provider_stub.received)) == ([[0.0, 1.0]], 3)


def test_chat_client_makes_five_attempts_on_a_200_that_is_not_an_object(provider_stub, llm_arguments):
    provider_stub.answer("chat/completions", 200, "null", times=6)
    chat = chat_client(llm_arguments)
    with pytest.raises(ProviderError) as raised:
        chat.complete(QUESTION)
    assert (raised.value.status, len(provider_stub.received)) == (200, 5)


@pytest.mark.parametrize("body", NOT_AN_OBJECT)
def test_chat_client_answers_after_a_200_that_is_not_an_object(body, provider_stub, llm_arguments):
    provider_stub.answer("chat/completions", 200, body)
    provider_stub.answer_completion("GET /pets", cost=0.125)
    answer = chat_client(llm_arguments).complete(QUESTION)
    assert (answer.content, len(provider_stub.received)) == ("GET /pets", 2)


def test_chat_client_accepts_a_200_on_the_first_attempt_whatever_its_data_key_holds(provider_stub, llm_arguments):
    reply = {"choices": [{"index": 0, "message": {"role": "assistant", "content": "GET /pets"}}], "data": []}
    provider_stub.answer("chat/completions", 200, json.dumps(reply))
    answer = chat_client(llm_arguments).complete(QUESTION)
    assert (answer.content, len(provider_stub.received)) == ("GET /pets", 1)


@pytest.mark.parametrize("body", CREDIT_WITHOUT_PAYLOAD)
def test_credit_read_tries_again_after_a_reply_without_its_payload(body, tmp_path, provider_stub):
    provider_stub.answer("credits", 200, body)
    provider_stub.answer_credits(10.0, 2.5)
    factory = ClientFactory(OPEN_WORKLOAD, CostLog(tmp_path / "costs.tsv", hard_cap=10.0))
    balance = factory.credit(API_KEY, base_url=provider_stub.base_url)
    assert (balance, len(provider_stub.received)) == (pytest.approx(7.5), 2)
