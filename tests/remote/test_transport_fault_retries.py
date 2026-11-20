"""Transient transport failures of the remote embedder: a dropped or refused connection, a timeout, a
truncated reply and a reply that is not JSON are tried again inside the same five attempts as HTTP 429 and
5xx; other 4xx raise at once; and a call still failing after the fifth attempt raises ProviderError, with
status 0 for a failure that came with no HTTP status, the status received otherwise, and a body carrying
the failure's text.

The provider stub in tests/conftest.py always answers whole, so faults on the wire come from the shared
loopback endpoint in tests/wire_faults.py, built through the `faulty_endpoint` fixture. It is scripted per
connection, counts each connection as one attempt, and answers an unscripted attempt 418 so that an attempt
no test planned for shows up in the assertion. The embedder is built with a zero backoff base.

A timeout involves no clock here. Racing a real socket timeout against a reply makes the status seen depend
on the machine's load, so the timeout cases replace urllib's urlopen, the third-party boundary, with a
scripted stand-in that raises what urllib raises and counts each call as one attempt. The response it returns
reads as http.client.HTTPResponse does: read and read1 hand out the body once and then b"", so a client that reads
in chunks until the body is drained ends.
"""

import http
import json
import urllib.error
from collections import deque
from email.message import Message

import numpy as np
import pytest
from wire_faults import closed_port_url, drop_after_request, drop_on_accept, reply, reset_after_request, send

from jsonrag import remote
from jsonrag.remote import HttpEmbedder, ProviderError, ProviderPreferences

ROUTING = ProviderPreferences(data_collection="deny")
# More than any truncated reply below sends, so the reader always comes up short.
DECLARED_LENGTH = 400

GOOD_BODY = json.dumps(
    {
        "object": "list",
        "data": [{"object": "embedding", "index": 0, "embedding": [0.0, 1.0]}],
        "model": "openai/text-embedding-3-small",
        "usage": {"prompt_tokens": 4, "total_tokens": 4, "cost": 0.0001},
    }
).encode()
CUT_SHORT = b'{"object": "list", "data": [{"index": 0, "emb'
NOT_JSON = b"<html><body>upstream gateway says no</body></html>"
ERROR_BODY = b'{"error": {"message": "Provider returned error"}}'
EMBEDDINGS_URL = "http://127.0.0.1:8080/api/v1/embeddings"

GOOD = send(reply(200, GOOD_BODY))
TRUNCATED_200 = send(reply(200, CUT_SHORT, declared=DECLARED_LENGTH))
NOT_JSON_200 = send(reply(200, NOT_JSON))
TRUNCATED_429 = send(reply(429, ERROR_BODY[:20], declared=DECLARED_LENGTH))
TRUNCATED_503 = send(reply(503, ERROR_BODY[:20], declared=DECLARED_LENGTH))

TRANSIENT_FAILURES = [
    pytest.param(drop_on_accept, id="connection-dropped-on-accept"),
    pytest.param(drop_after_request, id="connection-dropped-before-the-reply"),
    pytest.param(reset_after_request, id="connection-reset-before-the-reply"),
    pytest.param(TRUNCATED_200, id="200-truncated"),
    pytest.param(NOT_JSON_200, id="200-not-json"),
    pytest.param(TRUNCATED_429, id="429-error-body-truncated"),
    pytest.param(TRUNCATED_503, id="503-error-body-truncated"),
]

EXHAUSTED_STATUSES = [
    pytest.param(drop_on_accept, 0, id="connection-dropped-on-accept-has-no-status"),
    pytest.param(drop_after_request, 0, id="connection-dropped-before-the-reply-has-no-status"),
    pytest.param(reset_after_request, 0, id="connection-reset-has-no-status"),
    pytest.param(TRUNCATED_200, 200, id="200-truncated-keeps-200"),
    pytest.param(NOT_JSON_200, 200, id="200-not-json-keeps-200"),
    pytest.param(TRUNCATED_429, 429, id="429-error-body-truncated-keeps-429"),
    pytest.param(TRUNCATED_503, 503, id="503-error-body-truncated-keeps-503"),
]

EXHAUSTED_TEXTS = [
    pytest.param(drop_after_request, "closed", id="connection-dropped"),
    pytest.param(reset_after_request, "reset", id="connection-reset"),
    pytest.param(TRUNCATED_200, CUT_SHORT.decode().lower(), id="200-truncated-holds-what-was-sent"),
    pytest.param(NOT_JSON_200, NOT_JSON.decode().lower(), id="200-not-json-holds-what-was-sent"),
]

NOT_RETRIED = [
    pytest.param(400, id="400-bad-request"),
    pytest.param(401, id="401-unauthorized"),
    pytest.param(403, id="403-forbidden"),
    pytest.param(404, id="404-not-found"),
    pytest.param(422, id="422-unprocessable"),
]


class StandInResponse:
    """What urlopen returns, read as http.client.HTTPResponse reads: a context manager with the reply's status, whose
    read(n) and read1(n) each return up to n of the body's bytes not yet read (all of them when n is left out), so the
    body comes out once and then every read returns b"", and whose length is the count of bytes still unread, 0 once
    drained."""

    def __init__(self, status, body):
        self.status = status
        self.code = status
        self.headers = Message()
        self.headers["Content-Length"] = str(len(body))
        self.unread = body
        self.length = len(body)

    def __enter__(self):
        return self

    def __exit__(self, *failure):
        return False

    def getcode(self):
        return self.status

    def read(self, size=-1):
        return self.take(size)

    def read1(self, size=-1):
        return self.take(size)

    def take(self, size):
        """Up to size of the unread bytes, all of them when size is None or negative."""
        taken = self.unread if size is None or size < 0 else self.unread[:size]
        self.unread = self.unread[len(taken) :]
        self.length = len(self.unread)
        return taken

    def close(self):
        self.unread = b""
        self.length = 0


class StalledBody:
    """A reply's body whose every read times out; its length is unknown."""

    length = None

    def read(self, *size):
        raise TimeoutError("timed out")

    def read1(self, *size):
        raise TimeoutError("timed out")

    def close(self):
        return None


class StalledResponse(StandInResponse):
    """A reply that declares DECLARED_LENGTH bytes of body and whose every read times out, as a socket that stops
    sending does: its length stays at what was declared."""

    def __init__(self, status):
        super().__init__(status, b"")
        self.headers.replace_header("Content-Length", str(DECLARED_LENGTH))
        self.length = DECLARED_LENGTH

    def take(self, size):
        raise TimeoutError("timed out")


def timeout_before_reply():
    raise TimeoutError("timed out")


def timeout_inside_200_body():
    return StalledResponse(200)


def timeout_inside_error_body(code):
    """Each attempt raises a fresh HTTPError, as urllib does for a status of 400 or above."""

    def action():
        raise urllib.error.HTTPError(EMBEDDINGS_URL, code, http.HTTPStatus(code).phrase, Message(), StalledBody())

    return action


def answer_with_vectors():
    return StandInResponse(200, GOOD_BODY)


TIMEOUTS = [
    pytest.param(timeout_before_reply, id="timeout-before-the-reply"),
    pytest.param(timeout_inside_200_body, id="200-timeout-inside-the-body"),
    pytest.param(timeout_inside_error_body(429), id="429-timeout-inside-the-error-body"),
    pytest.param(timeout_inside_error_body(503), id="503-timeout-inside-the-error-body"),
]

TIMEOUT_STATUSES = [
    pytest.param(timeout_before_reply, 0, id="timeout-before-the-reply-has-no-status"),
    pytest.param(timeout_inside_200_body, 200, id="200-timeout-inside-the-body-keeps-200"),
    pytest.param(timeout_inside_error_body(429), 429, id="429-timeout-inside-the-error-body-keeps-429"),
    pytest.param(timeout_inside_error_body(503), 503, id="503-timeout-inside-the-error-body-keeps-503"),
]


class ScriptedUrlopen:
    """Stands in for urlopen: each call is one attempt and takes the next action; an unscripted call raises
    IndexError, so an attempt no test planned for fails that test."""

    def __init__(self, script):
        self.attempts = 0
        self._script = deque(script)

    def __call__(self, request, *args, **kwargs):
        self.attempts += 1
        return self._script.popleft()()


@pytest.fixture
def scripted_urlopen(monkeypatch):
    """Replace urlopen with a stand-in taking the actions given, one per attempt."""

    def install(*script):
        stand_in = ScriptedUrlopen(script)
        monkeypatch.setattr(remote.urllib.request, "urlopen", stand_in)
        return stand_in

    return install


def build_embedder(embedder_arguments, base_url):
    """An HTTP embedder bound for base_url, with a zero backoff base so a repeated attempt does not wait."""
    return HttpEmbedder(**{**embedder_arguments, "base_url": base_url}, routing=ROUTING, backoff=0.0)


@pytest.mark.parametrize("failure", TRANSIENT_FAILURES)
def test_embed_returns_the_vectors_after_two_failed_attempts(failure, faulty_endpoint, embedder_arguments):
    endpoint = faulty_endpoint(failure, failure, GOOD)
    vectors = build_embedder(embedder_arguments, endpoint.base_url).embed(["list all pets"], "document")
    assert (np.asarray(vectors).tolist(), endpoint.attempts) == ([[0.0, 1.0]], 3)


@pytest.mark.parametrize("timeout", TIMEOUTS)
def test_embed_returns_the_vectors_after_two_timed_out_attempts(timeout, scripted_urlopen, embedder_arguments):
    urlopen = scripted_urlopen(timeout, timeout, answer_with_vectors)
    vectors = build_embedder(embedder_arguments, EMBEDDINGS_URL).embed(["list all pets"], "document")
    assert (np.asarray(vectors).tolist(), urlopen.attempts) == ([[0.0, 1.0]], 3)


@pytest.mark.parametrize("failure", TRANSIENT_FAILURES)
def test_embed_returns_the_vectors_of_a_fifth_attempt_after_four_failures(failure, faulty_endpoint, embedder_arguments):
    endpoint = faulty_endpoint(failure, failure, failure, failure, GOOD)
    vectors = build_embedder(embedder_arguments, endpoint.base_url).embed(["list all pets"], "document")
    assert (np.asarray(vectors).tolist(), endpoint.attempts) == ([[0.0, 1.0]], 5)


@pytest.mark.parametrize("timeout", TIMEOUTS)
def test_embed_returns_the_vectors_of_a_fifth_attempt_after_four_timeouts(
    timeout, scripted_urlopen, embedder_arguments
):
    urlopen = scripted_urlopen(timeout, timeout, timeout, timeout, answer_with_vectors)
    vectors = build_embedder(embedder_arguments, EMBEDDINGS_URL).embed(["list all pets"], "document")
    assert (np.asarray(vectors).tolist(), urlopen.attempts) == ([[0.0, 1.0]], 5)


@pytest.mark.parametrize("failure", TRANSIENT_FAILURES)
def test_embed_makes_five_attempts_then_raises_provider_error(failure, faulty_endpoint, embedder_arguments):
    endpoint = faulty_endpoint(failure, failure, failure, failure, failure, GOOD)
    embedder = build_embedder(embedder_arguments, endpoint.base_url)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert endpoint.attempts == 5


@pytest.mark.parametrize("timeout", TIMEOUTS)
def test_embed_makes_five_attempts_then_raises_provider_error_on_timeouts(
    timeout, scripted_urlopen, embedder_arguments
):
    urlopen = scripted_urlopen(timeout, timeout, timeout, timeout, timeout, answer_with_vectors)
    embedder = build_embedder(embedder_arguments, EMBEDDINGS_URL)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert urlopen.attempts == 5


@pytest.mark.parametrize(("failure", "status"), EXHAUSTED_STATUSES)
def test_embed_exhausted_raises_the_status_the_failure_came_with(failure, status, faulty_endpoint, embedder_arguments):
    endpoint = faulty_endpoint(failure, failure, failure, failure, failure)
    embedder = build_embedder(embedder_arguments, endpoint.base_url)
    with pytest.raises(ProviderError) as raised:
        embedder.embed(["list all pets"], "document")
    assert raised.value.status == status


@pytest.mark.parametrize(("timeout", "status"), TIMEOUT_STATUSES)
def test_embed_exhausted_by_timeouts_raises_the_status_the_failure_came_with(
    timeout, status, scripted_urlopen, embedder_arguments
):
    scripted_urlopen(timeout, timeout, timeout, timeout, timeout)
    embedder = build_embedder(embedder_arguments, EMBEDDINGS_URL)
    with pytest.raises(ProviderError) as raised:
        embedder.embed(["list all pets"], "document")
    assert raised.value.status == status


@pytest.mark.parametrize(("failure", "text"), EXHAUSTED_TEXTS)
def test_embed_exhausted_raises_a_body_holding_the_failure_text(failure, text, faulty_endpoint, embedder_arguments):
    endpoint = faulty_endpoint(failure, failure, failure, failure, failure)
    embedder = build_embedder(embedder_arguments, endpoint.base_url)
    with pytest.raises(ProviderError) as raised:
        embedder.embed(["list all pets"], "document")
    assert text in raised.value.body.lower()


def test_embed_exhausted_by_a_timeout_before_the_reply_raises_a_body_holding_the_failure_text(
    scripted_urlopen, embedder_arguments
):
    scripted_urlopen(*[timeout_before_reply] * 5)
    embedder = build_embedder(embedder_arguments, EMBEDDINGS_URL)
    with pytest.raises(ProviderError) as raised:
        embedder.embed(["list all pets"], "document")
    assert "timed out" in raised.value.body.lower()


def test_embed_raises_status_zero_with_the_failure_text_when_the_connection_is_refused(embedder_arguments):
    embedder = build_embedder(embedder_arguments, closed_port_url())
    with pytest.raises(ProviderError) as raised:
        embedder.embed(["list all pets"], "document")
    assert (raised.value.status, "refused" in raised.value.body.lower()) == (0, True)


def test_embed_counts_every_failure_kind_against_the_same_five_attempts(faulty_endpoint, embedder_arguments):
    endpoint = faulty_endpoint(
        drop_after_request, TRUNCATED_503, NOT_JSON_200, TRUNCATED_200, reset_after_request, GOOD
    )
    embedder = build_embedder(embedder_arguments, endpoint.base_url)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert endpoint.attempts == 5


@pytest.mark.parametrize("status", NOT_RETRIED)
def test_embed_raises_at_once_on_a_status_that_is_not_retried(status, faulty_endpoint, embedder_arguments):
    endpoint = faulty_endpoint(send(reply(status, ERROR_BODY)), GOOD)
    embedder = build_embedder(embedder_arguments, endpoint.base_url)
    with pytest.raises(ProviderError) as raised:
        embedder.embed(["list all pets"], "document")
    assert (raised.value.status, raised.value.body, endpoint.attempts) == (status, ERROR_BODY.decode(), 1)


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param(drop_after_request, id="connection-dropped"),
        pytest.param(reset_after_request, id="connection-reset"),
        pytest.param(TRUNCATED_200, id="200-truncated"),
        pytest.param(NOT_JSON_200, id="200-not-json"),
    ],
)
def test_embed_waits_the_same_doubling_backoff_after_a_transient_failure(
    failure, faulty_endpoint, embedder_arguments, monkeypatch
):
    waits = []
    monkeypatch.setattr(remote.time, "sleep", waits.append)
    monkeypatch.setattr(remote.random, "uniform", lambda low, high: 1.0)
    endpoint = faulty_endpoint(failure, failure, failure, failure, failure)
    embedder = HttpEmbedder(**{**embedder_arguments, "base_url": endpoint.base_url}, routing=ROUTING, backoff=2.0)
    with pytest.raises(ProviderError):
        embedder.embed(["list all pets"], "document")
    assert waits == pytest.approx([2.0, 4.0, 8.0, 16.0])


def test_embed_stops_at_a_400_that_follows_a_transient_failure(faulty_endpoint, embedder_arguments):
    endpoint = faulty_endpoint(drop_after_request, send(reply(400, ERROR_BODY)), GOOD)
    embedder = build_embedder(embedder_arguments, endpoint.base_url)
    with pytest.raises(ProviderError) as raised:
        embedder.embed(["list all pets"], "document")
    assert (raised.value.status, endpoint.attempts) == (400, 2)
