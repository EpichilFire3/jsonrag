"""The routing guard and the client factory: each workload declares a data class, restricted or open;
restricted content goes only to a local model, Groq, or OpenRouter with `data_collection: "deny"`,
and a call that would send it anywhere else raises before any byte is sent; open content is not
held back (.spec/p1-harness-core.md, requirements 22 and 31, failure 39; ticket criteria 3 and 4).

The guard is a pure check of a destination, so its table names the providers' own addresses and no
request leaves the process. A local model is a listener on a loopback address and a hosted provider
sits at its own address, so the stub stands in only for a local model; a hosted provider pointed at
the stub is refused with nothing sent, and one at its own address is built and never called.
"""

import typing

import numpy as np
import pytest

from jsonrag.remote import HttpEmbedder, ProviderPreferences
from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.routing import DataClass, RoutingError, check_route
from jsonrag_eval.spend import CostLog

OPENROUTER = "https://openrouter.ai/api/v1"
GROQ = "https://api.groq.com/openai/v1"
ELSEWHERE = "https://api.openai.com/v1"
NO_PREFERENCE = ProviderPreferences()
ALLOW = ProviderPreferences(data_collection="allow")
DENY = ProviderPreferences(data_collection="deny")

RESTRICTED_REFUSED = [
    pytest.param("other", ELSEWHERE, NO_PREFERENCE, id="other-provider"),
    pytest.param("other", ELSEWHERE, DENY, id="other-provider-asking-deny"),
    pytest.param("openrouter", OPENROUTER, NO_PREFERENCE, id="openrouter-without-data-collection"),
    pytest.param("openrouter", OPENROUTER, ALLOW, id="openrouter-allowing-data-collection"),
    pytest.param("openrouter", ELSEWHERE, DENY, id="openrouter-declared-at-another-address"),
    pytest.param("openrouter", "https://openrouter.ai.attacker.example/api/v1", DENY, id="openrouter-lookalike-host"),
    pytest.param(
        "openrouter",
        "https://openrouter.ai@attacker.example/api/v1",
        DENY,
        id="openrouter-as-userinfo-of-another-host",
    ),
    pytest.param("openrouter", "http://127.0.0.1:8080/api/v1", DENY, id="openrouter-at-a-loopback-address"),
    pytest.param("groq", ELSEWHERE, NO_PREFERENCE, id="groq-declared-at-another-address"),
    pytest.param("groq", "http://127.0.0.1:8080/openai/v1", NO_PREFERENCE, id="groq-at-a-loopback-address"),
    pytest.param("local", ELSEWHERE, NO_PREFERENCE, id="local-declared-at-a-hosted-address"),
    pytest.param(
        "local",
        "http://localhost.attacker.example:8080/v1",
        NO_PREFERENCE,
        id="local-at-a-loopback-lookalike-host",
    ),
]

RESTRICTED_ALLOWED = [
    pytest.param("local", "http://127.0.0.1:8080/v1", NO_PREFERENCE, id="local-model-on-127.0.0.1"),
    pytest.param("local", "http://localhost:11434/v1", NO_PREFERENCE, id="local-model-on-localhost"),
    pytest.param("local", "http://[::1]:8080/v1", NO_PREFERENCE, id="local-model-on-ipv6-loopback"),
    pytest.param("groq", GROQ, NO_PREFERENCE, id="groq"),
    pytest.param("openrouter", OPENROUTER, DENY, id="openrouter-denying-data-collection"),
    pytest.param(
        "openrouter",
        OPENROUTER,
        ProviderPreferences(data_collection="deny", order=("deepinfra",)),
        id="openrouter-denying-data-collection-among-other-routing",
    ),
]

OPEN_ALLOWED = [
    pytest.param("other", ELSEWHERE, NO_PREFERENCE, id="other-provider"),
    pytest.param("openrouter", OPENROUTER, ALLOW, id="openrouter-allowing-data-collection"),
    pytest.param("openrouter", OPENROUTER, NO_PREFERENCE, id="openrouter-without-routing"),
]

HOSTED_AT_THE_STUB = [
    pytest.param("openrouter", DENY, id="openrouter-denying-data-collection"),
    pytest.param("groq", NO_PREFERENCE, id="groq"),
]

RESTRICTED_WORKLOADS = [
    pytest.param("W-REST", id="W-REST"),
    pytest.param("W-PM", id="W-PM"),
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


@pytest.mark.parametrize(("provider", "routing"), HOSTED_AT_THE_STUB)
def test_client_factory_refuses_a_hosted_provider_at_a_loopback_address_before_sending_anything(
    provider, routing, provider_stub, embedder_arguments, cost_log
):
    factory = ClientFactory("W-REST", cost_log)
    with pytest.raises(RoutingError):
        factory.embedder(**embedder_arguments, provider=provider, routing=routing)
    assert provider_stub.received == []


def test_client_factory_refuses_a_restricted_llm_client_at_a_loopback_address_before_sending_anything(
    provider_stub, llm_arguments, cost_log
):
    factory = ClientFactory("W-REST", cost_log)
    with pytest.raises(RoutingError):
        factory.llm(**llm_arguments, provider="openrouter", routing=DENY)
    assert provider_stub.received == []


@pytest.mark.parametrize("workload", RESTRICTED_WORKLOADS)
def test_client_factory_refuses_openrouter_allowing_data_collection_for_a_workload_declared_restricted(
    workload, embedder_arguments, cost_log
):
    factory = ClientFactory(workload, cost_log)
    with pytest.raises(RoutingError):
        factory.embedder(**{**embedder_arguments, "base_url": None}, provider="openrouter", routing=ALLOW)


def test_client_factory_builds_openrouter_allowing_data_collection_for_a_workload_declared_open(
    embedder_arguments, cost_log
):
    factory = ClientFactory("W-GURU", cost_log)
    embedder = factory.embedder(**{**embedder_arguments, "base_url": None}, provider="openrouter", routing=ALLOW)
    assert isinstance(embedder, HttpEmbedder)


def test_client_factory_builds_a_restricted_embedder_for_a_local_model(provider_stub, embedder_arguments, cost_log):
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.0001)
    factory = ClientFactory("W-REST", cost_log)
    embedder = factory.embedder(**embedder_arguments, provider="local", routing=NO_PREFERENCE)
    vectors = embedder.embed(["list all pets"], "document")
    assert np.asarray(vectors).tolist() == [[0.0, 1.0]]
