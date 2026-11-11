"""Remote embedder calls that fail with HTTP 429 or 5xx are retried with exponential backoff, up to
five attempts in all, and a call still failing after five attempts raises carrying the provider's
error (.spec/p1-harness-core.md, requirement 26 and failure 42; ticket criterion 2).

The stub answers each attempt and counts the attempts that reach it. The embedder is built with a
zero backoff base, so no test waits on the clock; the growth of the delay between attempts is not
asserted, because the spec gives no base delay or factor.
"""

import numpy as np
import pytest

from jsonrag.remote import HttpEmbedder, ProviderError, ProviderPreferences

ROUTING = ProviderPreferences(data_collection="deny")
FAILURE_BODY = '{"error": {"message": "Provider returned error"}}'

RETRIED = [
    pytest.param(429, id="429-too-many-requests"),
    pytest.param(500, id="500-lowest-5xx"),
    pytest.param(503, id="503-unavailable"),
    pytest.param(599, id="599-highest-5xx"),
]

NOT_RETRIED = [
    pytest.param(400, id="400-bad-request"),
    pytest.param(404, id="404-not-found"),
    pytest.param(428, id="428-just-below-429"),
    pytest.param(430, id="430-just-above-429"),
    pytest.param(499, id="499-just-below-5xx"),
]

PROVIDER_ERRORS = [
    pytest.param(
        429,
        '{"error": {"message": "Rate limit exceeded: free-models-per-min", "code": 429}}',
        "application/json",
        id="429-json-error",
    ),
    pytest.param(
        503,
        '{"error": {"message": "No endpoints available for this model", "code": 503}}',
        "application/json",
        id="503-json-error",
    ),
    pytest.param(
        502,
        "<html><body><h1>502 Bad Gateway</h1></body></html>",
        "text/html",
        id="502-html-page",
    ),
]


def build_embedder(embedder_arguments):
    """An HTTP embedder bound for the stub, with a zero backoff base so a retried call does not wait."""
    return HttpEmbedder(**embedder_arguments, routing=ROUTING, backoff=0.0)


@pytest.mark.parametrize("status", RETRIED)
def test_embed_makes_five_attempts_in_all_when_every_attempt_fails(status, provider_stub, embedder_arguments):
    provider_stub.answer("embeddings", status, FAILURE_BODY, times=6)
    embedder = build_embedder(embedder_arguments)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert len(provider_stub.received) == 5


@pytest.mark.parametrize("status", RETRIED)
def test_embed_returns_the_vectors_of_a_fifth_attempt_that_succeeds(status, provider_stub, embedder_arguments):
    provider_stub.answer("embeddings", status, FAILURE_BODY, times=4)
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.0001)
    vectors = build_embedder(embedder_arguments).embed(["list all pets"], "document")
    assert (np.asarray(vectors).tolist(), len(provider_stub.received)) == ([[0.0, 1.0]], 5)


def test_embed_makes_no_sixth_attempt_even_when_it_would_succeed(provider_stub, embedder_arguments):
    provider_stub.answer("embeddings", 503, FAILURE_BODY, times=5)
    provider_stub.answer_embeddings([[0.0, 1.0]], cost=0.0001)
    embedder = build_embedder(embedder_arguments)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")


@pytest.mark.parametrize(("status", "body", "content_type"), PROVIDER_ERRORS)
def test_embed_still_failing_after_five_attempts_raises_carrying_the_provider_error(
    status, body, content_type, provider_stub, embedder_arguments
):
    provider_stub.answer("embeddings", status, body, times=5, content_type=content_type)
    embedder = build_embedder(embedder_arguments)
    with pytest.raises(ProviderError) as failure:
        embedder.embed(["list all pets"], "document")
    assert (failure.value.status, failure.value.body) == (status, body)


@pytest.mark.parametrize("status", NOT_RETRIED)
def test_embed_makes_one_attempt_on_a_status_neither_429_nor_5xx(status, provider_stub, embedder_arguments):
    provider_stub.answer("embeddings", status, FAILURE_BODY, times=5)
    embedder = build_embedder(embedder_arguments)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert len(provider_stub.received) == 1
