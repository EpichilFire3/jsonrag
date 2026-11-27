"""Pausable stage limits: a stage that outlasts its wall-clock limit or makes no progress for the stall time pauses
the run, never stops it (.epf3/spec/p3-agent-card.md, requirements 37 and 46)."""

import _thread
import math
import threading
import time
from collections.abc import Callable
from types import TracebackType
from typing import Literal, Self

PauseReason = Literal["wall clock", "stall", "drift", "provider", "cap", "projection over cap"]

# A stage's limit is its projection times this; a resume recomputes it from the projection of what remains.
WALL_CLOCK_FACTOR = 1.25
STALL_SECONDS = 10 * 60


class RunPaused(Exception):
    """The run pauses, keeping everything recorded; `stage` is what was running and `reason` why it paused."""

    def __init__(self, reason: PauseReason, stage: str, detail: str = "") -> None:
        super().__init__(f"paused ({reason}) while running {stage}" + (f": {detail}" if detail else ""))
        self.reason: PauseReason = reason
        self.stage = stage


def wall_clock_limit(projection_seconds: float) -> float:
    """The limit of a stage from its projection; on a resume the projection is of the work still to do."""
    return projection_seconds * WALL_CLOCK_FACTOR


class StageLimits:
    """Held around a stage. The stage calls `progress` as it works; a call past the limit or the stall time raises
    RunPaused. A stage inside one long step makes no calls, so a watchdog thread interrupts the main thread for it. With
    no limit (the first slice, before any projection exists) only the stall rule applies."""

    def __init__(
        self,
        limit_seconds: float = math.inf,
        stall_seconds: float = STALL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        poll_seconds: float = 1.0,
    ) -> None:
        self.limit_seconds = limit_seconds
        self.stall_seconds = stall_seconds
        self.clock = clock
        self.poll_seconds = poll_seconds
        self.stage = ""
        self.reason: PauseReason | None = None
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
            raise RunPaused(self.reason, self.stage) from None

    def progress(self, stage: str) -> None:
        self.stage = stage
        reason = self.find_overrun()
        self.last_progress = self.clock()
        if reason:
            raise RunPaused(reason, stage)

    def find_overrun(self) -> PauseReason | None:
        now = self.clock()
        if now - self.started > self.limit_seconds:
            return "wall clock"
        return "stall" if now - self.last_progress > self.stall_seconds else None

    def watch(self) -> None:
        while not self.done.wait(self.poll_seconds):
            if reason := self.find_overrun():
                self.reason = reason
                _thread.interrupt_main()
                return
