"""The waits between a remote call's attempts. The wait before attempt k + 1 is the backoff base times
2 ** (k - 1) times the jitter draw, five attempts in all, so four waits at most. The base is configurable
through the client factory's embedder for the re-check only: the routine's 1.0 s stays every other caller's
default, and the P1 card's 15.0 s makes the four waits 15, 30, 60 and 120 s, about 4 minutes.

The clock and the jitter are the external boundaries here: jsonrag.remote waits through its time module and
draws through its random module, and both are replaced for one test, so no test waits and each wait is a
literal.
"""

import pytest

from jsonrag import remote
from jsonrag.remote import HttpEmbedder, ProviderError, ProviderPreferences
from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.spend import CostLog

NO_PREFERENCE = ProviderPreferences()
FAILURE_BODY = '{"error": {"message": "Provider returned error"}}'

CARD_WAITS = [
    pytest.param(1.0, [15.0, 30.0, 60.0, 120.0], id="jitter-draw-of-one"),
    pytest.param(0.5, [7.5, 15.0, 30.0, 60.0], id="jitter-draw-of-one-half"),
]


@pytest.fixture
def recorded_waits(monkeypatch):
    """The waits jsonrag.remote asks for, in order, with the jitter draw set by calling set_jitter."""
    waits = []

    def set_jitter(draw):
        monkeypatch.setattr(remote.random, "uniform", lambda low, high: draw)

    monkeypatch.setattr(remote.time, "sleep", waits.append)
    set_jitter(1.0)
    waits_and_jitter = (waits, set_jitter)
    return waits_and_jitter


def factory_embedder(tmp_path, embedder_arguments, **backoff):
    """An embedder the client factory builds for an open workload, bound for the stub."""
    factory = ClientFactory("w-guru", CostLog(tmp_path / "costs.tsv", hard_cap=10.0))
    return factory.embedder(**embedder_arguments, provider="local", routing=NO_PREFERENCE, **backoff)


@pytest.mark.parametrize(("draw", "expected"), CARD_WAITS)
def test_factory_embedder_waits_the_doubling_backoff_of_the_base_it_is_given(
    draw, expected, recorded_waits, tmp_path, provider_stub, embedder_arguments
):
    waits, set_jitter = recorded_waits
    set_jitter(draw)
    provider_stub.answer("embeddings", 503, FAILURE_BODY, times=5)
    embedder = factory_embedder(tmp_path, embedder_arguments, backoff=15.0)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert waits == pytest.approx(expected)


def test_factory_embedder_given_no_base_waits_the_one_second_default(
    recorded_waits, tmp_path, provider_stub, embedder_arguments
):
    waits, _ = recorded_waits
    provider_stub.answer("embeddings", 503, FAILURE_BODY, times=5)
    embedder = factory_embedder(tmp_path, embedder_arguments)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert waits == pytest.approx([1.0, 2.0, 4.0, 8.0])


def test_embed_waits_only_between_the_attempts_it_makes(recorded_waits, provider_stub, embedder_arguments):
    waits, _ = recorded_waits
    provider_stub.answer("embeddings", 503, FAILURE_BODY, times=2)
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.0001)
    HttpEmbedder(**embedder_arguments, routing=NO_PREFERENCE, backoff=15.0).embed(["list all pets"], "document")
    assert waits == pytest.approx([15.0, 30.0])


def test_embed_answered_on_the_first_attempt_does_not_wait(recorded_waits, provider_stub, embedder_arguments):
    waits, _ = recorded_waits
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.0001)
    HttpEmbedder(**embedder_arguments, routing=NO_PREFERENCE, backoff=15.0).embed(["list all pets"], "document")
    assert waits == []


def test_embed_refused_with_http_400_does_not_wait(recorded_waits, provider_stub, embedder_arguments):
    waits, _ = recorded_waits
    provider_stub.answer("embeddings", 400, FAILURE_BODY)
    embedder = HttpEmbedder(**embedder_arguments, routing=NO_PREFERENCE, backoff=15.0)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert waits == []
