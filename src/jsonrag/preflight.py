"""The no-spend preflight: each step runs offline under its own fixed bound, and a step over its bound fails the
preflight by name. No request leaves the machine: a connection to any other host fails the step
(.epf3/spec/p3-agent-card.md, requirements 40 and 51)."""

import ipaddress
import os
import socket
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from unittest import mock

from jsonrag.contracts import Frozen
from jsonrag.stage_limits import RunPaused, StageLimits

DEFAULT_BOUND_SECONDS = 60.0


class PreflightFailed(Exception):
    """A step ran over its bound or tried to leave the machine; the message names the step."""


class OffMachineRequest(BaseException):
    """A request left the machine. A BaseException, so that no library's `except Exception` fallback swallows it."""


class PreflightStep(Frozen):
    name: str
    work: Callable[[Callable[[str], None]], None]  # given the step's progress call
    bound_seconds: float = DEFAULT_BOUND_SECONDS


class StepTime(Frozen):
    step: str
    seconds: float


def is_loopback(host: object) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(str(host)).is_loopback
    except ValueError:
        return False


@contextmanager
def refuse_hub_downloads() -> Iterator[None]:
    """Sets Hugging Face offline for the block, so that the tokenizers' Rust downloader, which no Python socket guard
    sees, cannot reach the network. huggingface_hub reads the variable once, at import, so its constant is set too."""
    with (
        mock.patch.dict(os.environ, {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}),
        mock.patch("huggingface_hub.constants.HF_HUB_OFFLINE", True),
    ):
        yield


@contextmanager
def refuse_off_machine() -> Iterator[None]:
    """Fails every IPv4 or IPv6 connection to an address that is not this machine's loopback, for the block."""
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex

    def check_address(sock: socket.socket, address: object) -> None:
        host = address[0] if isinstance(address, tuple) else None
        if sock.family in (socket.AF_INET, socket.AF_INET6) and not is_loopback(host):
            raise OffMachineRequest(f"the preflight tried to reach {address!r}")

    def guarded_connect(sock: socket.socket, address: "socket._Address") -> None:
        check_address(sock, address)
        connect(sock, address)

    def guarded_connect_ex(sock: socket.socket, address: "socket._Address") -> int:
        check_address(sock, address)
        return connect_ex(sock, address)

    socket.socket.connect = guarded_connect
    socket.socket.connect_ex = guarded_connect_ex
    try:
        yield
    finally:
        socket.socket.connect = connect
        socket.socket.connect_ex = connect_ex


def run_step(step: PreflightStep, clock: Callable[[], float] = time.monotonic) -> StepTime:
    """Runs one step under its bound. `clock` is the one the bound reads; the step's own progress calls (or the
    watchdog, for a step that makes none) end it once it is over."""
    started = time.perf_counter()
    try:
        with StageLimits(step.bound_seconds, stall_seconds=step.bound_seconds, clock=clock) as limits:
            step.work(limits.progress)
    except RunPaused as paused:
        raise PreflightFailed(
            f"preflight step {step.name} ran over its {step.bound_seconds:g}-second bound"
        ) from paused
    except OffMachineRequest as refused:
        raise PreflightFailed(f"preflight step {step.name} failed: {refused}") from refused
    return StepTime(step=step.name, seconds=time.perf_counter() - started)


def run_preflight(steps: Sequence[PreflightStep], clock: Callable[[], float] = time.monotonic) -> list[StepTime]:
    """Runs the steps in order, offline, and stops at the first that fails. Nothing here makes a paid call."""
    with refuse_hub_downloads(), refuse_off_machine():
        return [run_step(step, clock) for step in steps]
