"""What every stage 2b request carries: the one endpoint each model is pinned to, the fixed sampling
settings, the on-disk response cache a paused run resumes from, and the pause itself. Spec requirements
18 and 35 to 39."""

import hashlib
import json
import os
from collections.abc import Mapping
from pathlib import Path

from pydantic import JsonValue

from jsonrag.contracts import Frozen
from jsonrag.remote import ProviderPreferences
from jsonrag.stage_limits import RunPaused as PausedRun

ATTEMPTS = 8
# Statuses retried beyond the shared 429 and 5xx; any other error status fails the call at once.
ALSO_RETRIED_STATUSES = frozenset({408, 409, 425})
# Phase 0's first delay and its ceiling: the wait doubles from the first, up to the ceiling.
BACKOFF_SECONDS = 5.0
MAX_BACKOFF_SECONDS = 120.0
# One attempt's wall clock, from the request to the last byte of its reply. Phase 0's calls answered in seconds, so
# five minutes only ever ends an attempt that has stopped answering (requirement 71); it is then a transport error.
ATTEMPT_DEADLINE_SECONDS = 300.0
SETTINGS: dict[str, JsonValue] = {
    "temperature": 0,
    "seed": 20261109,
    "max_tokens": 1024,
    "usage": {"include": True},
}
# P2's 1,024 cut off 41 replies, so the agent loop (P3-agent spec, requirement 3) sends 4,096.
AGENT_SETTINGS: dict[str, JsonValue] = SETTINGS | {"max_tokens": 4096}


class Pin(Frozen):
    """One model's single endpoint, and its reasoning setting."""

    provider: str
    quantization: str | None
    reasoning: Mapping[str, JsonValue]

    def routing(self) -> ProviderPreferences:
        return ProviderPreferences(
            data_collection="deny",
            order=(self.provider,),
            allow_fallbacks=False,
            require_parameters=True,
            quantizations=None if self.quantization is None else (self.quantization,),
        )


PINS: dict[str, Pin] = {
    "deepseek/deepseek-v4.1-flash": Pin(provider="DeepInfra", quantization="fp8", reasoning={"enabled": False}),
    "google/gemma-4-31b-it": Pin(provider="Novita", quantization="bf16", reasoning={"enabled": False}),
    "openai/gpt-oss-20b": Pin(provider="Groq", quantization=None, reasoning={"effort": "low"}),
}


class RunPaused(PausedRun):
    """A pinned provider is down, or a call used all its attempts. The run writes the rows it has and
    stops cleanly; rerunning it resumes from the response cache. The provider is never switched."""

    def __init__(self, model: str, provider: str, cause: Exception):
        Exception.__init__(self, f"{model} on {provider} did not answer after {ATTEMPTS} attempts: {cause}")
        self.reason = "provider"
        self.stage = model
        self.model = model
        self.provider = provider


class ToolCallRejected(Exception):
    """The pinned provider refused to return the model's reply because the tool call it wrote does not parse (P3 card
    Addendum 8). It is the model's own output, not an outage, so an agent task ends on it with a failed row rather than
    pausing the run; only a call that failed this way on every attempt is rejected."""

    def __init__(self, model: str, provider: str, cause: Exception):
        super().__init__(f"{model} on {provider} rejected the model's tool call: {cause}")
        self.model = model
        self.provider = provider


# The provider's own words for a tool call it refuses to return, as OpenRouter passes them through: arguments that are
# not JSON (seen from Groq as HTTP 502 "Upstream error from Groq: Failed to parse tool call arguments as JSON",
# 2026-11-29), and Groq's other server-side tool-call checks (arguments off the schema, a tool not in the request).
# Crusoe refuses a turn whose history carries back a call whose arguments are not JSON (HTTP 400 "Assistant tool call
# function.arguments must be valid JSON.", 2026-11-29). The agent loop wraps such a call before it goes back
# (P3 card Addendum 10), so this is the last resort if a provider still refuses one.
TOOL_CALL_REJECTIONS = (
    "Failed to parse tool call arguments as JSON",
    "tool call validation failed",
    "Failed to call a function",
    "tool_use_failed",
    "tool call function.arguments must be valid JSON",
)


class OffPinProvider(PausedRun):
    """A reply was served by a provider other than the pinned one. The run pauses and never switches provider; the
    reply is logged with its cost but never cached, so a resume sends the request again."""

    def __init__(self, model: str, pinned: str, served: str | None):
        super().__init__("provider", model, f"served by {served!r}, but pinned to {pinned}")
        self.model = model
        self.pinned = pinned
        self.served = served


class Usage(Frozen):
    """What a reply billed, None for a figure it does not report."""

    prompt_tokens: int | None = None
    output_tokens: int | None = None  # reasoning included
    reasoning_tokens: int | None = None
    cost: float | None = None


class ToolCall(Frozen):
    """One tool call of a reply, its arguments the JSON text the model wrote, parsed only when the call is answered."""

    id: str
    name: str
    arguments: str


class Completion(Frozen):
    """A reply's content, and the model and provider it reports, None for one it does not name, and the usage it
    reported, kept with the cached reply so that a reply answered from the cache prices as it did when sent.
    A call's whole record also holds the finish reason, when it was sent, how long it took from the first attempt to the
    reply (waits between attempts included) and how many attempts it used; a reply answered from the cache keeps
    those of the call that was sent, and says so in `from_cache`."""

    content: str
    model: str | None
    provider: str | None
    usage: Usage | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    finish_reason: str | None = None
    sent_at: str | None = None
    duration_seconds: float | None = None
    attempts: int | None = None
    from_cache: bool = False


class ResponseCache:
    """One file per accepted reply, keyed by the endpoint, the full request body and a tag. The tag is never sent: it
    lets a call that repeats another's request, the A/A repeat, be stored and looked up on its own."""

    def __init__(self, directory: Path):
        self._directory = directory
        directory.mkdir(parents=True, exist_ok=True)

    def _path(self, url: str, body: Mapping[str, JsonValue], tag: str) -> Path:
        parts = [url, body, tag] if tag else [url, body]  # an untagged call keeps the key it had before tags existed
        key = hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()
        return self._directory / f"{key}.json"

    def get(self, url: str, body: Mapping[str, JsonValue], tag: str = "") -> Completion | None:
        path = self._path(url, body, tag)
        return Completion.model_validate_json(path.read_text()) if path.exists() else None

    def put(self, url: str, body: Mapping[str, JsonValue], completion: Completion, tag: str = "") -> None:
        path = self._path(url, body, tag)
        # A crash between write and rename leaves no half-written entry for a resume to trust.
        partial = path.with_suffix(".partial")
        partial.write_text(completion.model_dump_json())
        os.replace(partial, path)
