"""What the dry run and the bridge check share (the P2-assembly spec, requirements 36 to 38): the endpoint they send
through, the stop that ends a gate so that the user decides, and the record each gate writes when it ends, before any
measured row exists. A measured run reads the records back through `require_gates`."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

from jsonrag.remote import BACKOFF_SECONDS, ProviderError
from jsonrag_eval.clients import ChatClient, ChatMessage, ClientFactory
from jsonrag_eval.pinned import PINS, Completion, ResponseCache, RunPaused
from jsonrag_eval.spend import SpendCapReached

DRY_RUN = "dry_run.json"
BRIDGE_CHECK = "bridge_check.json"


class GateStopped(Exception):
    """A gate found what requirements 36 to 38 stop the run for; the message says what. The run stops and the user
    decides."""


class GateError(Exception):
    """A measured run was asked to start without both gates having passed."""


class Endpoint(NamedTuple):
    """Where the gates send: OpenRouter by default, a loopback stub when `base_url` names one."""

    factory: ClientFactory
    api_key: str
    base_url: str | None = None
    backoff: float = BACKOFF_SECONDS

    def client(self, model: str, cache: Path) -> ChatClient:
        """A pinned client whose replies are cached in `cache`, a directory of the gate's own: a gate's replies never
        serve a measured row."""
        return self.factory.pinned_llm(
            api_key=self.api_key, model=model, cache=ResponseCache(cache), base_url=self.base_url, backoff=self.backoff
        )


def send(client: ChatClient, model: str, messages: tuple[ChatMessage, ...]) -> Completion:
    """One reply, or GateStopped when the request was refused under the routing, the pinned provider did not answer, the
    spend cap was reached, or the reply names a provider other than the pin's. Providers are compared by name: a
    reply does not report its quantization."""
    pin = PINS[model]
    try:
        reply = client.complete(messages)
    except ProviderError as refused:
        raise GateStopped(f"{model} was refused under the routing: {refused}") from refused
    except RunPaused as paused:
        raise GateStopped(str(paused)) from paused
    except SpendCapReached as capped:
        raise GateStopped(str(capped)) from capped
    if reply.provider != pin.provider:
        raise GateStopped(f"{model} was served by {reply.provider!r}, but is pinned to {pin.provider}")
    return reply


def write_record(directory: Path, name: str, record: Mapping[str, object]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / name).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")


def require_gates(directory: Path) -> None:
    """Raises GateError naming each gate whose record is missing or did not pass; a measured run calls it before its
    first row."""
    problems = []
    for name in (DRY_RUN, BRIDGE_CHECK):
        path = directory / name
        if not path.is_file():
            problems.append(f"{name} was not recorded")
        elif not json.loads(path.read_text(encoding="utf-8"))["passed"]:
            problems.append(f"{name} did not pass")
    if problems:
        raise GateError(f"no measured row may be written: {'; '.join(problems)}")
