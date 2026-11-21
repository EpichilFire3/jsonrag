"""What the dry run and the bridge check share (the P2-assembly spec, requirements 36 to 38): the endpoint they send
through, the stop that ends a gate so that the user decides, and the record each gate writes when it ends, before any
measured row exists. A measured run reads the records back through `require_gates`."""

from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from pydantic import BaseModel, ConfigDict, ValidationError

from jsonrag.contracts import Frozen
from jsonrag.remote import BACKOFF_SECONDS, Attempt, ProviderError
from jsonrag_eval.clients import ChatClient, ChatMessage, ClientFactory
from jsonrag_eval.pinned import PINS, Completion, ResponseCache
from jsonrag_eval.spend import SpendCapReached

DRY_RUN = "dry_run.json"
BRIDGE_CHECK = "bridge_check.json"


class GateStopped(Exception):
    """A gate found what requirements 36 to 38 stop the run for; the message says what. The run stops and the user
    decides."""


class GateError(Exception):
    """A measured run was asked to start without both gates having passed, or a gate's record cannot be read."""


class GateRecord(Frozen):
    """What every gate's record holds: whether the gate passed. The bridge check, the dry run and the preflight each
    extend it with their own findings."""

    has_passed: bool


class _Verdict(BaseModel):
    """The one field `require_gates` reads of any gate's record."""

    model_config = ConfigDict(extra="ignore")

    has_passed: bool


class Endpoint(NamedTuple):
    """Where the gates send: OpenRouter by default, a loopback stub when `base_url` names one."""

    factory: ClientFactory
    api_key: str
    base_url: str | None = None
    backoff: float = BACKOFF_SECONDS

    def make_client(
        self, model: str, cache: Path, on_attempt: Callable[[Attempt], None] = lambda event: None
    ) -> ChatClient:
        """A pinned client whose replies are cached in `cache`: a gate's own directory, so that a gate's replies never
        serve a measured row, or the measured run's."""
        return self.factory.pinned_llm(
            api_key=self.api_key,
            model=model,
            cache=ResponseCache(cache),
            base_url=self.base_url,
            backoff=self.backoff,
            on_attempt=on_attempt,
        )


def send(client: ChatClient, model: str, messages: tuple[ChatMessage, ...], tag: str = "") -> Completion:
    """One call's whole record, or GateStopped when the request was refused under the routing, the spend cap was
    reached, or the reply names a provider other than the pin's. Providers are compared by name: a reply does not
    report its quantization. RunPaused, a pinned provider that did not answer, is not a stop: it pauses the run, which
    resumes from the response cache, so it propagates."""
    pin = PINS[model]
    try:
        reply = client.call(messages, tag)
    except ProviderError as refused:
        raise GateStopped(f"{model} was refused under the routing: {refused}") from refused
    except SpendCapReached as capped:
        raise GateStopped(str(capped)) from capped
    if reply.provider != pin.provider:
        raise GateStopped(f"{model} was served by {reply.provider!r}, but is pinned to {pin.provider}")
    return reply


def write_gate_record(record: GateRecord, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(record.model_dump_json(indent=1) + "\n", encoding="utf-8")


def read_gate_record[Record: BaseModel](model: type[Record], path: Path) -> Record:
    """The record at path. A missing or unreadable record, or one that is not shaped as `model`, is a GateError."""
    if not path.is_file():
        raise GateError(f"no gate record at {path}")
    try:
        return model.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, UnicodeDecodeError) as error:
        raise GateError(f"gate record at {path} is unreadable ({type(error).__name__}: {error})") from error


def require_gates(directory: Path) -> None:
    """Raises GateError naming each gate whose record is missing, unreadable or did not pass; a measured run calls it
    before its first row."""
    problems = []
    for name in (DRY_RUN, BRIDGE_CHECK):
        path = directory / name
        if not path.is_file():
            problems.append(f"{name} was not recorded")
            continue
        try:
            has_passed = read_gate_record(_Verdict, path).has_passed
        except GateError as unreadable:
            problems.append(f"{name} is unreadable: {unreadable}")
        else:
            if not has_passed:
                problems.append(f"{name} did not pass")
    if problems:
        raise GateError(f"no measured row may be written: {'; '.join(problems)}")
