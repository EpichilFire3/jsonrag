"""What every pinned request carries: the one endpoint each model is pinned to, the fixed sampling settings (with a
larger reply cap for the agent loop), the on-disk response cache a paused run resumes from, and the pause itself."""

import fcntl
import gzip
import hashlib
import json
import os
import re
from collections.abc import Mapping, Sequence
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
# five minutes only ever ends an attempt that has stopped answering; it is then a transport error.
ATTEMPT_DEADLINE_SECONDS = 300.0
SETTINGS: dict[str, JsonValue] = {
    "temperature": 0,
    "seed": 20261109,
    "max_tokens": 1024,
    "usage": {"include": True},
}
# P2's 1,024 cut off 41 replies, so the agent loop sends 4,096.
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
    """The pinned provider refused to return the model's reply because the tool call it wrote does not parse. It is
    the model's own output, not an outage, so an agent task ends on it with a failed row rather than pausing the run;
    only a call that failed this way on every attempt is rejected."""

    def __init__(self, model: str, provider: str, cause: Exception):
        super().__init__(f"{model} on {provider} rejected the model's tool call: {cause}")
        self.model = model
        self.provider = provider


# The provider's own words for a tool call it refuses to return, as OpenRouter passes them through: arguments that are
# not JSON (seen from Groq as HTTP 502 "Upstream error from Groq: Failed to parse tool call arguments as JSON",
# 2026-11-29), and Groq's other server-side tool-call checks (arguments off the schema, a tool not in the request).
# Crusoe refuses a turn whose history carries back a call whose arguments are not JSON (HTTP 400 "Assistant tool call
# function.arguments must be valid JSON.", 2026-11-29). The agent loop wraps such a call before it goes back,
# so this is the last resort if a provider still refuses one.
TOOL_CALL_REJECTIONS = (
    "Failed to parse tool call arguments as JSON",
    # Groq, HTTP 400 in the attended run's held-out slice (2026-12-08): "Upstream error from Groq: Parsing failed. The model
    # generated output that could not be parsed." with a failed_generation: the model's own output, as above.
    "The model generated output that could not be parsed",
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


CACHE_LOG = "response_cache.jsonl"  # the live cache: one line per accepted reply, {"id": <key>, "reply": <Completion>}
CACHE_PACK = f"{CACHE_LOG}.gz"  # the same lines packed when a run ends, P2's results/response_cache.jsonl.gz
KEY = re.compile(r"[0-9a-f]{64}")


class ResponseCache:
    """Accepted replies, keyed by the endpoint, the full request body and a tag. The tag is never sent: it lets a call
    that repeats another's request, the A/A repeat, be stored and looked up on its own.

    `directory` holds the cache as JSON Lines: response_cache.jsonl, one line appended per reply as it is accepted, and
    response_cache.jsonl.gz, those lines packed when a run ends (`pack`). Both are read, and so are the one-file-per-reply
    entries (<key>.json) an older cache wrote. `seeds` are other caches' packs or logs, read and never written, so a
    re-run replays another run's replies. A run is one process calling in sequence; each append also
    takes an exclusive lock on the log, so a second process on the same cache cannot interleave a line. A line a crash
    cut short is dropped when the cache opens, so the next append starts a line of its own and no half entry is
    trusted."""

    def __init__(self, directory: Path, seeds: Sequence[Path] = ()):
        self._directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self._log = directory / CACHE_LOG
        self._seeded: dict[str, JsonValue] = {}
        for seed in seeds:
            self._seeded.update(self._read(seed))
        self._own: dict[str, JsonValue] = {
            path.stem: json.loads(path.read_text(encoding="utf-8")) for path in self._legacy_files()
        }
        self._own.update(self._read(directory / CACHE_PACK))
        self._drop_cut_line()
        self._own.update(self._read(self._log))

    def _key(self, url: str, body: Mapping[str, JsonValue], tag: str) -> str:
        parts = [url, body, tag] if tag else [url, body]  # an untagged call keeps the key it had before tags existed
        return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()

    def _path(self, url: str, body: Mapping[str, JsonValue], tag: str) -> Path:
        """The file an older cache kept the reply in; its stem is the key."""
        return self._directory / f"{self._key(url, body, tag)}.json"

    def _legacy_files(self) -> list[Path]:
        return sorted(path for path in self._directory.glob("*.json") if KEY.fullmatch(path.stem))

    @staticmethod
    def _read(path: Path) -> dict[str, JsonValue]:
        """The entries of a log or a pack; a last line with no newline (cut by a crash) is left out."""
        if not path.exists():
            return {}
        is_packed = ".gz" in path.suffixes  # a pack, or a pack being written (.gz.partial)
        entries: dict[str, JsonValue] = {}
        with gzip.open(path, "rt", encoding="utf-8") if is_packed else path.open(encoding="utf-8") as lines:
            for line in lines:
                if not line.endswith("\n"):
                    break
                entry = json.loads(line)
                entries[entry["id"]] = entry["reply"]
        return entries

    def _drop_cut_line(self) -> None:
        if not self._log.exists():
            return
        data = self._log.read_bytes()
        if data and not data.endswith(b"\n"):
            self._log.write_bytes(data[: data.rfind(b"\n") + 1])

    def get(self, url: str, body: Mapping[str, JsonValue], tag: str = "") -> Completion | None:
        key = self._key(url, body, tag)
        reply = self._own.get(key, self._seeded.get(key))
        return None if reply is None else Completion.model_validate(reply)

    def put(self, url: str, body: Mapping[str, JsonValue], completion: Completion, tag: str = "") -> None:
        key = self._key(url, body, tag)
        reply = json.loads(completion.model_dump_json())
        line = json.dumps({"id": key, "reply": reply}) + "\n"
        with self._log.open("a", encoding="utf-8") as log:
            fcntl.flock(log, fcntl.LOCK_EX)
            log.write(line)
        self._own[key] = reply

    def pack(self) -> int:
        """Packs this cache's own replies (never a seed's) into response_cache.jsonl.gz and removes the log and any
        older one-file entries once the pack reads back equal; the number of replies packed."""
        if not self._own:
            return 0
        pack, partial = self._directory / CACHE_PACK, self._directory / f"{CACHE_PACK}.partial"
        with gzip.open(partial, "wt", encoding="utf-8") as out:
            for key, reply in self._own.items():
                out.write(json.dumps({"id": key, "reply": reply}) + "\n")
        if self._read(partial) != self._own:
            partial.unlink()
            raise OSError(f"{partial} does not read back the cache's replies; nothing removed")
        os.replace(partial, pack)
        self._log.unlink(missing_ok=True)
        for path in self._legacy_files():
            path.unlink()
        return len(self._own)
