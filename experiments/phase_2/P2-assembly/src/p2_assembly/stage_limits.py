"""A stage's wall-clock budget, which the caller supplies, and its stall rule (the P2-assembly spec, requirements 40,
46 and 56)."""

import _thread
import threading
import time
from collections.abc import Callable
from types import TracebackType
from typing import Literal, Self

Reason = Literal["budget", "stalled"]

# Stage 2a's wall-clock maximum (requirement 81): its measured ceiling may not exceed it. It changes only by an addendum
# to the card, never by an option.
STAGE_2A_MAXIMUM_MINUTES = 240


class StageStopped(Exception):
    """The stage outlasted its budget or made no progress for the stall time; `stage` is what was running."""

    def __init__(self, reason: Reason, stage: str) -> None:
        super().__init__(f"stopped ({reason}) while running {stage}")
        self.reason: Reason = reason
        self.stage = stage


class StageLimits:
    """Held around a stage. The stage calls `progress` as it works; a call past the budget or the stall time raises
    StageStopped. A stage inside one long step makes no calls, so a watchdog thread interrupts the main thread
    for it: that reaches Python code, and a single C call (a tokenizer, the yaml writer) is cut when it returns."""

    def __init__(
        self,
        budget_seconds: float,
        stall_seconds: float = 10 * 60,
        clock: Callable[[], float] = time.monotonic,
        poll_seconds: float = 1.0,
    ) -> None:
        self.budget_seconds = budget_seconds
        self.stall_seconds = stall_seconds
        self.clock = clock
        self.poll_seconds = poll_seconds
        self.stage = ""
        self.reason: Reason | None = None
        self.started = 0.0
        self.last_progress = 0.0
        self.done = threading.Event()
        self.watchdog = threading.Thread(target=self.watch, daemon=True)

    def __enter__(self) -> Self:
        self.started = self.last_progress = self.clock()
        self.watchdog.start()
        return self

    def __exit__(
        self, error_type: type[BaseException] | None, error: BaseException | None, traceback: TracebackType | None
    ) -> None:
        self.done.set()
        self.watchdog.join()
        if self.reason is not None and error_type is KeyboardInterrupt:
            raise StageStopped(self.reason, self.stage) from None

    def progress(self, stage: str) -> None:
        self.stage = stage
        reason = self.find_overrun()
        self.last_progress = self.clock()
        if reason:
            raise StageStopped(reason, stage)

    def find_overrun(self) -> Reason | None:
        now = self.clock()
        if now - self.started > self.budget_seconds:
            return "budget"
        return "stalled" if now - self.last_progress > self.stall_seconds else None

    def watch(self) -> None:
        while not self.done.wait(self.poll_seconds):
            if reason := self.find_overrun():
                self.reason = reason
                _thread.interrupt_main()
                return
