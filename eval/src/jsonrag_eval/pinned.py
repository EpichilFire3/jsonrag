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

ATTEMPTS = 8
# Phase 0's first delay; the wait doubles from here, so a down provider is waited on for minutes.
BACKOFF_SECONDS = 5.0
SETTINGS: dict[str, JsonValue] = {
    "temperature": 0,
    "seed": 20261109,
    "max_tokens": 1024,
    "usage": {"include": True},
}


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


class RunPaused(Exception):
    """A pinned provider is down, or a call used all its attempts. The run writes the rows it has and
    stops cleanly; rerunning it resumes from the response cache. The provider is never switched."""

    def __init__(self, model: str, provider: str, cause: Exception):
        super().__init__(f"{model} on {provider} did not answer after {ATTEMPTS} attempts: {cause}")
        self.model = model
        self.provider = provider


class ResponseCache:
    """One file per accepted reply, keyed by the endpoint, the full request body and a repeat tag, so a
    repeat of the same request is a separate entry."""

    def __init__(self, directory: Path):
        self._directory = directory
        directory.mkdir(parents=True, exist_ok=True)

    def _path(self, url: str, body: Mapping[str, JsonValue], repeat: int) -> Path:
        key = hashlib.sha256(json.dumps([url, body, repeat], sort_keys=True).encode()).hexdigest()
        return self._directory / f"{key}.txt"

    def get(self, url: str, body: Mapping[str, JsonValue], repeat: int) -> str | None:
        path = self._path(url, body, repeat)
        return path.read_text() if path.exists() else None

    def put(self, url: str, body: Mapping[str, JsonValue], repeat: int, content: str) -> None:
        path = self._path(url, body, repeat)
        # A crash between write and rename leaves no half-written entry for a resume to trust.
        partial = path.with_suffix(".partial")
        partial.write_text(content)
        os.replace(partial, path)
