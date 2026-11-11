"""The routing guard and the client factory: each workload declares a data class, restricted or open;
restricted content goes only to a local model, Groq, or OpenRouter with `data_collection: "deny"`,
and a call that would send it anywhere else raises before any byte is sent; open content is not
held back (.spec/p1-harness-core.md, requirements 22 and 31, failure 39; ticket criteria 3 and 4).

The guard is a pure check of a destination, so its table names the providers' own addresses and no
request leaves the process. The client factory tests point every client at the local stub, which
records whatever reaches it.
"""

import typing

import numpy as np
import pytest

from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.routing import DataClass, RoutingError, check_route
from jsonrag_eval.spend import CostLog

OPENROUTER = "https://openrouter.ai/api/v1"
GROQ = "https://api.groq.com/openai/v1"
ELSEWHERE = "https://api.openai.com/v1"
DENY = {"data_collection": "deny"}
CHAT_MODEL = "meta-llama/llama-3.3-70b-instruct"

RESTRICTED_REFUSED = [
    pytest.param("other", ELSEWHERE, {}, id="other-provider"),
    pytest.param("other", ELSEWHERE, DENY, id="other-provider-asking-deny"),
    pytest.param("openrouter", OPENROUTER, {}, id="openrouter-without-data-collection"),
    pytest.param("openrouter", OPENROUTER, {"data_collection": "allow"}, id="openrouter-allowing-data-collection"),
    pytest.param("openrouter", OPENROUTER, {"data_collection": None}, id="openrouter-data-collection-null"),
    pytest.param("openrouter", OPENROUTER, {"data_collection": ""}, id="openrouter-data-collection-empty"),
    pytest.param("openrouter", OPENROUTER, {"data_collection": "DENY"}, id="openrouter-deny-in-the-wrong-case"),
    pytest.param("openrouter", ELSEWHERE, DENY, id="openrouter-declared-at-another-address"),
    pytest.param("openrouter", "https://openrouter.ai.attacker.example/api/v1", DENY, id="openrouter-lookalike-host"),
    pytest.param(
        "openrouter",
        "https://openrouter.ai@attacker.example/api/v1",
        DENY,
        id="openrouter-as-userinfo-of-another-host",
    ),
    pytest.param("groq", ELSEWHERE, {}, id="groq-declared-at-another-address"),
    pytest.param("local", ELSEWHERE, {}, id="local-declared-at-a-hosted-address"),
    pytest.param("local", "http://localhost.attacker.example:8080/v1", {}, id="local-at-a-loopback-lookalike-host"),
]

RESTRICTED_ALLOWED = [
    pytest.param("local", "http://127.0.0.1:8080/v1", {}, id="local-model-on-127.0.0.1"),
    pytest.param("local", "http://localhost:11434/v1", {}, id="local-model-on-localhost"),
    pytest.param("local", "http://[::1]:8080/v1", {}, id="local-model-on-ipv6-loopback"),
    pytest.param("groq", GROQ, {}, id="groq"),
    pytest.param("openrouter", OPENROUTER, DENY, id="openrouter-denying-data-collection"),
    pytest.param(
        "openrouter",
        OPENROUTER,
        {"data_collection": "deny", "order": ["deepinfra"], "allow_fallbacks": False},
        id="openrouter-denying-data-collection-among-other-routing",
    ),
]

OPEN_ALLOWED = [
    pytest.param("other", ELSEWHERE, {}, id="other-provider"),
    pytest.param("openrouter", OPENROUTER, {"data_collection": "allow"}, id="openrouter-allowing-data-collection"),
    pytest.param("openrouter", OPENROUTER, {}, id="openrouter-without-routing"),
]

ROUTINGS_WITHOUT_DENY = [
    pytest.param({}, id="no-routing"),
    pytest.param({"data_collection": "allow"}, id="data-collection-allowed"),
]

OPEN_DESTINATIONS = [
    pytest.param("other", {}, id="other-provider"),
    pytest.param("openrouter", {"data_collection": "allow"}, id="openrouter-allowing-data-collection"),
]


@pytest.fixture
def cost_log(tmp_path):
    """The run's cost log, with a hard cap no test here comes near."""
    return CostLog(tmp_path / "costs.tsv", hard_cap=10.0)


def test_workload_data_class_is_restricted_or_open():
    assert set(typing.get_args(DataClass)) == {"restricted", "open"}


@pytest.mark.parametrize(("provider", "base_url", "routing"), RESTRICTED_REFUSED)
def test_routing_guard_refuses_restricted_content_bound_elsewhere(provider, base_url, routing):
    with pytest.raises(RoutingError):
        check_route("restricted", provider, base_url, routing)


@pytest.mark.parametrize(("provider", "base_url", "routing"), RESTRICTED_ALLOWED)
def test_routing_guard_lets_restricted_content_go_to_an_allowed_destination(provider, base_url, routing):
    assert check_route("restricted", provider, base_url, routing) is None


@pytest.mark.parametrize(("provider", "base_url", "routing"), OPEN_ALLOWED)
def test_routing_guard_lets_open_content_go_to_any_destination(provider, base_url, routing):
    assert check_route("open", provider, base_url, routing) is None


@pytest.mark.parametrize("routing", ROUTINGS_WITHOUT_DENY)
def test_client_factory_refuses_a_restricted_embedder_for_a_non_deny_endpoint_before_sending_anything(
    routing, provider_stub, embedder_arguments, cost_log
):
    factory = ClientFactory("restricted", cost_log)
    with pytest.raises(RoutingError):
        factory.embedder(**embedder_arguments, provider="openrouter", routing=routing)
    assert provider_stub.received == []


@pytest.mark.parametrize("routing", ROUTINGS_WITHOUT_DENY)
def test_client_factory_refuses_a_restricted_llm_client_for_a_non_deny_endpoint_before_sending_anything(
    routing, provider_stub, cost_log
):
    factory = ClientFactory("restricted", cost_log)
    with pytest.raises(RoutingError):
        factory.llm(
            provider="openrouter",
            api_key="sk-or-v1-stub",
            model=CHAT_MODEL,
            routing=routing,
            base_url=provider_stub.base_url,
        )
    assert provider_stub.received == []


def test_client_factory_builds_a_restricted_embedder_for_a_local_model(provider_stub, embedder_arguments, cost_log):
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.0001)
    embedder = ClientFactory("restricted", cost_log).embedder(**embedder_arguments, provider="local", routing={})
    vectors = embedder.embed(["list all pets"], "document")
    assert np.asarray(vectors).tolist() == [[0.0, 1.0]]


@pytest.mark.parametrize(("provider", "routing"), OPEN_DESTINATIONS)
def test_client_factory_builds_an_open_embedder_for_any_endpoint(
    provider, routing, provider_stub, embedder_arguments, cost_log
):
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.0001)
    embedder = ClientFactory("open", cost_log).embedder(**embedder_arguments, provider=provider, routing=routing)
    vectors = embedder.embed(["list all pets"], "document")
    assert np.asarray(vectors).tolist() == [[0.0, 1.0]]
