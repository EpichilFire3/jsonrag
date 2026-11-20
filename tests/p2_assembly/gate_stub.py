"""OpenRouter on loopback for the gate tests (.spec/p2-assembly-card.md, Failure 36 to 38, Addendum 8 requirement 72):
the dry run, the bridge check, and the record both leave for the measured run.

GateStub answers what the gates send to OpenRouter, on 127.0.0.1 only:
- POST /api/v1/chat/completions: a whole completion naming the requested model and the provider its test sets for that
  model (the pin's, as OpenRouter reports it, unless the case says otherwise), or the refusal its test sets for that
  model. The content is the one its test sets for the request's user turn, or "not json" when none is set; usage
  reports the output tokens its test sets and no cost.
- GET /api/v1/models/<author>/<slug>/endpoints: OpenRouter's endpoint listing for a pinned model, with a decoy endpoint
  of another provider at a far higher price first and the pinned endpoint (provider and quantization of
  jsonrag_eval.pinned.PINS) at the prices its test sets second, prices in USD per token.
- GET /api/v1/credits: a balance of USD 10.
Anything else is a 404. Every request is recorded as (method, path, JSON body).

Phase 0's harness makes valid bridge replies: its selftest's build_request(doc, unit, gold) returns a request that
phase 0's grader accepts, serialised with json.dumps; "not json" grades invalid. The harness is loaded by path as
p2_assembly.phase_0 loads it, with the harness directory and eval/corpus on sys.path for the import only.
"""

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pytest

CHECKOUT = Path(__file__).resolve().parents[2]
HARNESS = CHECKOUT / "experiments" / "phase_0" / "P0-llm-screen" / "harness"
CORPUS_CODE = CHECKOUT / "eval" / "corpus"
API_ROOT = "/api/v1"
DEEPSEEK = "deepseek/deepseek-v4.1-flash"
GEMMA = "google/gemma-4-31b-it"
GPT_OSS = "openai/gpt-oss-20b"
REPLY_PROVIDER = {DEEPSEEK: "DeepInfra", GEMMA: "Novita", GPT_OSS: "Groq"}
PIN_LISTING = {DEEPSEEK: ("DeepInfra", "fp8"), GEMMA: ("Novita", "bf16"), GPT_OSS: ("Groq", None)}
DECOY_PRICE = 0.00002
INVALID_REPLY = "not json"


class GateStub:
    """OpenRouter on a free loopback port, answering by the model and user turn each request names. base_url is its
    API root."""

    def __init__(self) -> None:
        self.received: list[tuple[str, str, object]] = []
        self.providers = dict(REPLY_PROVIDER)
        self.refused: dict[str, tuple[int, str]] = {}
        self.prices = {model: (0.0, 0.0) for model in REPLY_PROVIDER}
        self.contents: dict[str, str] = {}
        self.output_tokens = 3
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

    def chat_requests(self) -> list[dict]:
        """The JSON body of each chat completion request, in the order received."""
        with self._lock:
            return [body for _, route, body in self.received if route == f"{API_ROOT}/chat/completions"]

    def respond(self, method: str, path: str, raw: bytes) -> tuple[int, str]:
        body = json.loads(raw) if raw else None
        route = urlsplit(path).path
        with self._lock:
            self.received.append((method, route, body))
        models_prefix = f"{API_ROOT}/models/"
        if method == "POST" and route == f"{API_ROOT}/chat/completions":
            return self._completion(body)
        if method == "GET" and route == f"{API_ROOT}/credits":
            return 200, json.dumps({"data": {"total_credits": 10.0, "total_usage": 0.0}})
        if method == "GET" and route.startswith(models_prefix) and route.endswith("/endpoints"):
            return self._listing(route[len(models_prefix) : -len("/endpoints")])
        return 404, json.dumps({"error": {"message": f"no answer for {method} {route}", "code": 404}})

    def _completion(self, body: dict) -> tuple[int, str]:
        model = body["model"]
        if model in self.refused:
            return self.refused[model]
        user = [message["content"] for message in body["messages"] if message["role"] == "user"]
        content = self.contents.get(user[-1] if user else "", INVALID_REPLY)
        payload = {
            "id": "gen-1763510400-stub",
            "provider": self.providers[model],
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
            "usage": {
                "prompt_tokens": 12,
                "completion_tokens": self.output_tokens,
                "total_tokens": 12 + self.output_tokens,
                "cost": 0.0,
            },
        }
        return 200, json.dumps(payload)

    def _listing(self, model: str) -> tuple[int, str]:
        if model not in PIN_LISTING:
            return 404, json.dumps({"error": {"message": f"model {model} not found", "code": 404}})
        provider, quantization = PIN_LISTING[model]
        prompt, completion = self.prices[model]
        payload = {
            "data": {
                "id": model,
                "name": model,
                "created": 1762905600,
                "description": "A model served through the stub.",
                "architecture": {
                    "tokenizer": "Other",
                    "instruct_type": None,
                    "modality": "text->text",
                    "input_modalities": ["text"],
                    "output_modalities": ["text"],
                },
                "endpoints": [
                    listed_endpoint(model, "Together", "fp16", DECOY_PRICE, DECOY_PRICE),
                    listed_endpoint(model, provider, quantization, prompt, completion),
                ],
            }
        }
        return 200, json.dumps(payload)


def listed_endpoint(model, provider, quantization, prompt, completion):
    """One endpoint of OpenRouter's listing, every field it documents."""
    return {
        "name": f"{provider} | {model}",
        "model_name": model,
        "context_length": 131072,
        "pricing": {
            "prompt": prompt,
            "completion": completion,
            "request": 0.0,
            "image": 0.0,
            "web_search": 0.0,
            "internal_reasoning": 0.0,
        },
        "provider_name": provider,
        "tag": provider.lower(),
        "quantization": quantization,
        "max_completion_tokens": 32768,
        "max_prompt_tokens": None,
        "supported_parameters": ["max_tokens", "temperature", "seed", "reasoning", "include_reasoning"],
        "status": 0,
        "uptime_last_30m": 99.5,
        "supports_implicit_caching": False,
    }


def _handler_for(stub: GateStub):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._reply("GET")

        def do_POST(self) -> None:
            self._reply("POST")

        def _reply(self, method: str) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            status, body = stub.respond(method, self.path, self.rfile.read(length))
            encoded = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, format, *args) -> None:
            return None

    return Handler


def load_selftest():
    """Phase 0's selftest module, loaded by path with the harness directory and eval/corpus on sys.path for the
    import only."""
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(CORPUS_CODE))
        patch.syspath_prepend(str(HARNESS))
        spec = importlib.util.spec_from_file_location("phase_0_selftest", HARNESS / "selftest.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


def valid_reply(phase_0, selftest, task):
    """A reply phase 0's grader accepts for task: the selftest's request for the task's gold operation, as JSON."""
    doc = phase_0.common.load_doc(task.doc)
    return json.dumps(selftest.build_request(doc, phase_0.unit(task), task.gold))


def bridge_contents(phase_0, selftest, valid):
    """The reply to each of phase 0's 40 tasks, by its user turn: a valid reply for the first `valid` tasks in phase
    0's file order and "not json" for the rest."""
    tasks = phase_0.tasks()
    return {
        **{phase_0.user_text(task): valid_reply(phase_0, selftest, task) for task in tasks[:valid]},
        **{phase_0.user_text(task): INVALID_REPLY for task in tasks[valid:]},
    }
