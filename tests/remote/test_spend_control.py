"""Spend control: every paid call's usage.cost is appended to the run's cost log; the run stops when
the logged total reaches the card's hard cap and reports the cap and the logged total; the cost log
is written even then; and the OpenRouter credit balance is read before and after
(.spec/p1-harness-core.md, requirement 23 and failure 40; ticket criteria 5 and 6).

Paid calls go through clients the client factory builds for an open workload, against the local
stub, whose answers carry usage.cost the way OpenRouter's do. The cost log is read back as the
tab-separated file it is published as, by its cost_usd column. Costs are binary-exact where a sum
is compared, so no expectation depends on float rounding.
"""

import asyncio
import csv

import numpy as np
import pytest

from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.spend import CostLog, SpendCapReached, read_credit

API_KEY = "sk-or-v1-stub"
CHAT_MODEL = "meta-llama/llama-3.3-70b-instruct"
OPEN_ROUTING = {"data_collection": "allow"}
QUESTION = [{"role": "user", "content": "Which operation lists the pets?"}]
CONCURRENT_QUERIES = [
    "list all pets",
    "create a pet",
    "show a pet by id",
    "delete a pet",
    "authorise a payment",
    "cancel a payment",
    "refund a payment",
    "health check",
]

COSTS_AS_REPORTED = [
    pytest.param(0.25, id="quarter-dollar"),
    pytest.param(1e-07, id="five-token-embedding"),
]

CAP_REACHED = [
    pytest.param(0.5, 0.5, (0.5, 0.5), id="logged-total-at-the-cap"),
    pytest.param(0.5, 0.75, (0.5, 0.75), id="logged-total-above-the-cap"),
]

CREDIT_REPLIES = [
    pytest.param(10.0, 2.5, 7.5, id="part-spent"),
    pytest.param(10.0, 0.0, 10.0, id="nothing-spent"),
    pytest.param(5.0, 5.0, 0.0, id="all-spent"),
]


def logged_costs(path):
    """The costs the cost log at path holds, in the order they were appended."""
    with path.open(newline="", encoding="utf-8") as log:
        return [float(row["cost_usd"]) for row in csv.DictReader(log, delimiter="\t")]


def paid_embedder(cost_log, embedder_arguments):
    """An HTTP embedder the client factory builds for an open workload, bound for the stub."""
    factory = ClientFactory("open", cost_log)
    return factory.embedder(**embedder_arguments, provider="openrouter", routing=OPEN_ROUTING)


def paid_chat_client(cost_log, base_url):
    """An LLM client the client factory builds for an open workload, bound for the stub."""
    factory = ClientFactory("open", cost_log)
    return factory.llm(provider="openrouter", api_key=API_KEY, model=CHAT_MODEL, routing=OPEN_ROUTING, base_url=base_url)


@pytest.mark.parametrize("cost", COSTS_AS_REPORTED)
def test_paid_embedding_call_appends_its_cost_to_the_cost_log(cost, tmp_path, provider_stub, embedder_arguments):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=cost)
    embedder = paid_embedder(CostLog(log_path, hard_cap=10.0), embedder_arguments)
    embedder.embed(["list all pets"], "document")
    assert logged_costs(log_path) == pytest.approx([cost])


def test_paid_calls_append_each_cost_in_the_order_they_complete(tmp_path, provider_stub, embedder_arguments):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.25)
    provider_stub.answer_embeddings([[1.0, 0.0]], cost=0.5)
    embedder = paid_embedder(CostLog(log_path, hard_cap=10.0), embedder_arguments)
    embedder.embed(["list all pets"], "document")
    embedder.embed(["health check"], "document")
    assert logged_costs(log_path) == pytest.approx([0.25, 0.5])


def test_concurrent_paid_calls_each_append_their_cost(tmp_path, provider_stub, embedder_arguments):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.125, times=8)
    embedder = paid_embedder(CostLog(log_path, hard_cap=10.0), embedder_arguments)

    async def embed_concurrently():
        return await asyncio.gather(*(embedder.aembed([query], "query") for query in CONCURRENT_QUERIES))

    asyncio.run(embed_concurrently())
    assert logged_costs(log_path) == pytest.approx([0.125] * 8)


def test_paid_llm_call_appends_its_cost_to_the_cost_log(tmp_path, provider_stub):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer_completion("GET /pets", cost=0.125)
    chat = paid_chat_client(CostLog(log_path, hard_cap=10.0), provider_stub.base_url)
    chat.complete(QUESTION)
    assert logged_costs(log_path) == pytest.approx([0.125])


def test_paid_call_below_the_hard_cap_completes(tmp_path, provider_stub, embedder_arguments):
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.75)
    embedder = paid_embedder(CostLog(tmp_path / "costs.tsv", hard_cap=1.0), embedder_arguments)
    vectors = embedder.embed(["list all pets"], "document")
    assert np.asarray(vectors).tolist() == [[0.0, 1.0]]


@pytest.mark.parametrize(("cap", "cost", "reported"), CAP_REACHED)
def test_paid_call_reaching_the_hard_cap_stops_the_run_reporting_the_cap_and_the_logged_total(
    cap, cost, reported, tmp_path, provider_stub, embedder_arguments
):
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=cost)
    embedder = paid_embedder(CostLog(tmp_path / "costs.tsv", hard_cap=cap), embedder_arguments)
    with pytest.raises(SpendCapReached) as stop:
        embedder.embed(["list all pets"], "document")
    assert (stop.value.cap, stop.value.logged) == pytest.approx(reported)


def test_logged_total_across_calls_reaching_the_hard_cap_stops_the_run(tmp_path, provider_stub, embedder_arguments):
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.25)
    provider_stub.answer_embeddings([[1.0, 0.0]], cost=0.75)
    embedder = paid_embedder(CostLog(tmp_path / "costs.tsv", hard_cap=1.0), embedder_arguments)
    # Given: a first paid call logs 0.25, below the cap of 1.0.
    embedder.embed(["list all pets"], "document")
    with pytest.raises(SpendCapReached) as stop:
        embedder.embed(["health check"], "document")
    assert (stop.value.cap, stop.value.logged) == pytest.approx((1.0, 1.0))


def test_llm_call_reaching_the_hard_cap_stops_the_run(tmp_path, provider_stub):
    provider_stub.answer_completion("GET /pets", cost=0.125)
    chat = paid_chat_client(CostLog(tmp_path / "costs.tsv", hard_cap=0.125), provider_stub.base_url)
    with pytest.raises(SpendCapReached) as stop:
        chat.complete(QUESTION)
    assert (stop.value.cap, stop.value.logged) == pytest.approx((0.125, 0.125))


def test_cost_log_is_written_when_the_hard_cap_stops_the_run(tmp_path, provider_stub, embedder_arguments):
    log_path = tmp_path / "costs.tsv"
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.75)
    embedder = paid_embedder(CostLog(log_path, hard_cap=0.5), embedder_arguments)
    with pytest.raises(SpendCapReached):
        embedder.embed(["list all pets"], "document")
    assert logged_costs(log_path) == pytest.approx([0.75])


def test_run_stopped_at_the_hard_cap_sends_no_further_paid_call(tmp_path, provider_stub, embedder_arguments):
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.5)
    provider_stub.answer_embeddings([[1.0, 0.0]], cost=0.25)
    embedder = paid_embedder(CostLog(tmp_path / "costs.tsv", hard_cap=0.5), embedder_arguments)
    # Given: the first paid call brings the logged total to the cap of 0.5.
    with pytest.raises(SpendCapReached):
        embedder.embed(["list all pets"], "document")
    with pytest.raises(SpendCapReached):
        embedder.embed(["health check"], "document")
    assert len(provider_stub.received) == 1


@pytest.mark.parametrize(("total_credits", "total_usage", "expected"), CREDIT_REPLIES)
def test_credit_read_returns_the_openrouter_credit_still_unspent(total_credits, total_usage, expected, provider_stub):
    provider_stub.answer_credits(total_credits, total_usage)
    assert read_credit(provider_stub.base_url, API_KEY) == pytest.approx(expected)


def test_credit_reads_around_a_run_return_each_balance(provider_stub):
    provider_stub.answer_credits(10.0, 2.5)
    provider_stub.answer_credits(10.0, 3.25)
    before = read_credit(provider_stub.base_url, API_KEY)
    after = read_credit(provider_stub.base_url, API_KEY)
    assert (before, after) == pytest.approx((7.5, 6.75))
