"""A local stand-in for the remote providers the clients talk to, and the arguments an HTTP embedder
bound for it takes (.spec/p1-harness-core.md, requirements 16, 22, 23 and 26).

The stub is the external boundary the surface declares: an OpenAI-compatible provider on 127.0.0.1
at a free port, laid out like OpenRouter's API, whose root is /api/v1 with /embeddings,
/chat/completions and /credits beneath it. No test reaches a hosted endpoint and none reads a keys
file. A test scripts the answers it needs, in order, per endpoint, each in the full shape the
provider sends; every request the stub receives is recorded, so a test can assert that nothing was
sent or how many attempts reached the provider. An unscripted embeddings request is answered with
one deterministic unit-length vector per input text, so the embedder conformance suite can run
against the stub; any other unscripted request is answered 404 and fails the test that made it.
"""

import hashlib
import json
import math
import threading
from collections import deque
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

API_ROOT = "/api/v1"
ENDPOINTS = {
    ("POST", f"{API_ROOT}/embeddings"): "embeddings",
    ("POST", f"{API_ROOT}/chat/completions"): "chat/completions",
    ("GET", f"{API_ROOT}/credits"): "credits",
}
EMBEDDING_MODEL = "openai/text-embedding-3-small"
CHAT_MODEL = "meta-llama/llama-3.3-70b-instruct"


@dataclass(frozen=True)
class Received:
    """One request as it reached the stub: its method, its path and its JSON body, if any."""

    method: str
    path: str
    body: object


@dataclass(frozen=True)
class Answer:
    """One scripted answer: a status and a body sent verbatim."""

    status: int
    body: str
    content_type: str


def unit_vector(text: str) -> list[float]:
    """A deterministic unit-length vector of eight floats for one input text."""
    raw = [byte + 1.0 for byte in hashlib.sha256(text.encode()).digest()[:8]]
    norm = math.sqrt(sum(value * value for value in raw))
    return [value / norm for value in raw]


def count_words_and_special_tokens(text: str) -> int:
    """A stand-in for a model's own tokenizer: one token per whitespace-separated word, plus the two
    special tokens a BERT-style tokenizer adds around every input."""
    return len(text.split()) + 2


class ProviderStub:
    """An OpenAI-compatible provider on a free loopback port. base_url is its API root."""

    def __init__(self) -> None:
        self.received: list[Received] = []
        self._scripts: dict[str, deque[Answer]] = {endpoint: deque() for endpoint in ENDPOINTS.values()}
        self._lock = threading.Lock()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _handler_for(self))
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self.base_url = f"http://127.0.0.1:{self._server.server_address[1]}{API_ROOT}"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()

    def answer(self, endpoint: str, status: int, body: str, *, times: int = 1, content_type: str = "application/json"):
        """Script the next `times` answers of an endpoint ("embeddings", "chat/completions" or
        "credits"): a status and a body sent verbatim."""
        with self._lock:
            self._scripts[endpoint].extend([Answer(status, body, content_type)] * times)

    def answer_embeddings(
        self, vectors: list[list[float]], *, cost: float | None, tokens: int = 4, times: int = 1
    ) -> None:
        """Script a successful embeddings answer, one vector per input text, with usage of tokens in
        all, priced at cost; a cost of None leaves usage.cost out, as a provider that does not price
        its replies does."""
        usage: dict[str, float] = {"prompt_tokens": tokens, "total_tokens": tokens}
        if cost is not None:
            usage["cost"] = cost
        payload = {
            "object": "list",
            "data": [
                {"object": "embedding", "index": index, "embedding": vector} for index, vector in enumerate(vectors)
            ],
            "model": EMBEDDING_MODEL,
            "usage": usage,
        }
        self.answer("embeddings", 200, json.dumps(payload), times=times)

    def answer_completion(self, content: str, *, cost: float, times: int = 1) -> None:
        """Script a successful chat completion answering with content, priced at cost."""
        payload = {
            "id": "gen-1762905600-stub",
            "provider": "DeepInfra",
            "model": CHAT_MODEL,
            "object": "chat.completion",
            "created": 1762905600,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": content},
                }
            ],
            "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15, "cost": cost},
        }
        self.answer("chat/completions", 200, json.dumps(payload), times=times)

    def answer_credits(self, total_credits: float, total_usage: float) -> None:
        """Script one answer of OpenRouter's credits endpoint."""
        payload = {"data": {"total_credits": total_credits, "total_usage": total_usage}}
        self.answer("credits", 200, json.dumps(payload))

    def respond(self, method: str, path: str, raw: bytes) -> Answer:
        body = json.loads(raw) if raw else None
        endpoint = ENDPOINTS.get((method, path))
        with self._lock:
            self.received.append(Received(method, path, body))
            script = self._scripts.get(endpoint)
            scripted = script.popleft() if script else None
        if scripted is not None:
            return scripted
        if endpoint == "embeddings":
            return _embeddings_for(body)
        unhandled = {"error": {"message": f"no answer scripted for {method} {path}", "code": 404}}
        return Answer(404, json.dumps(unhandled), "application/json")


def _embeddings_for(body) -> Answer:
    """The unscripted embeddings answer: one unit vector per input text, in input order."""
    inputs = body["input"]
    texts = [inputs] if isinstance(inputs, str) else inputs
    tokens = sum(len(text.split()) for text in texts)
    payload = {
        "object": "list",
        "data": [
            {"object": "embedding", "index": index, "embedding": unit_vector(text)} for index, text in enumerate(texts)
        ],
        "model": body.get("model", EMBEDDING_MODEL),
        "usage": {"prompt_tokens": tokens, "total_tokens": tokens},
    }
    return Answer(200, json.dumps(payload), "application/json")


def _handler_for(stub: ProviderStub):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._reply("GET")

        def do_POST(self) -> None:
            self._reply("POST")

        def _reply(self, method: str) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            answer = stub.respond(method, self.path, self.rfile.read(length))
            encoded = answer.body.encode()
            self.send_response(answer.status)
            self.send_header("Content-Type", answer.content_type)
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, format, *args) -> None:
            return None

    return Handler


@pytest.fixture
def provider_stub():
    """A provider stub serving on a free loopback port for one test."""
    stub = ProviderStub()
    stub.start()
    yield stub
    stub.stop()


@pytest.fixture
def embedder_arguments(provider_stub):
    """The keyword arguments of an HTTP embedder bound for the stub, routing excepted: every test
    states the routing it means, and the provider when the embedder comes from the client factory."""
    return {
        "base_url": provider_stub.base_url,
        "api_key": "sk-or-v1-stub",
        "model": EMBEDDING_MODEL,
        "revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "input_limit": 8191,
        "prefixes": {"document": "passage: ", "query": "query: "},
        "token_counter": count_words_and_special_tokens,
    }


@pytest.fixture
def llm_arguments(provider_stub):
    """The keyword arguments of an LLM client bound for the stub, routing and provider excepted."""
    return {"base_url": provider_stub.base_url, "api_key": "sk-or-v1-stub", "model": CHAT_MODEL}
