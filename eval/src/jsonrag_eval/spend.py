"""The run's cost log and its hard cap. The credit balance is read in clients.ClientFactory.credit.
Spec requirements 23 and 40."""

import threading
import time
from pathlib import Path

HEADER = "timestamp\tcost_usd\testimated\tmodel\tprovider\n"


class SpendCapReached(Exception):
    def __init__(self, cap: float, logged: float):
        super().__init__(f"spend cap {cap} reached: logged total {logged}")
        self.cap = cap
        self.logged = logged


class MissingCost(Exception):
    """A paid reply carried no usage.cost and nothing to estimate one from."""


class CostLog:
    """Every paid call's cost, appended as it completes so a crash loses none. The file exists from
    construction, and a log that is already there is continued: its total counts."""

    def __init__(self, path: Path, hard_cap: float):
        self.path = path
        self.hard_cap = hard_cap
        self._lock = threading.Lock()
        if path.exists():
            self.total = sum(float(line.split("\t")[1]) for line in path.read_text().splitlines()[1:])
        else:
            path.write_text(HEADER)
            self.total = 0.0

    def check(self) -> None:
        if self.total >= self.hard_cap:
            raise SpendCapReached(self.hard_cap, self.total)

    def append(self, cost: float, estimated: bool, model: str, provider: str) -> None:
        with self._lock:
            with self.path.open("a") as log:
                log.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')}\t{cost:.8f}\t{int(estimated)}\t{model}\t{provider}\n")
            self.total += cost
            self.check()


class ModelMeter:
    """Logs one model's paid calls, each with the model and provider its reply reports, or the ones it was built with
    when the reply names none. A reply without usage.cost is logged at
    the configured price per token, marked estimated, and counts toward the cap; with no price the call fails
    closed. A free model's reply without a cost, and no configured price, logs nothing. With a deferred stop,
    the call that reaches the cap still returns its reply; the stop comes from check(), before the next call."""

    def __init__(
        self,
        log: CostLog,
        price_per_token: float | None,
        is_paid: bool,
        model: str,
        provider: str,
        is_stop_deferred: bool = False,
    ):
        self._log = log
        self._price = price_per_token
        self._is_paid = is_paid
        self._model = model
        self._provider = provider
        self._is_stop_deferred = is_stop_deferred

    def check(self) -> None:
        self._log.check()

    def record(self, cost: float | None, tokens: int, model: str | None = None, provider: str | None = None) -> None:
        try:
            self._record(cost, tokens, model or self._model, provider or self._provider)
        except SpendCapReached:
            if not self._is_stop_deferred:
                raise

    def _record(self, cost: float | None, tokens: int, model: str, provider: str) -> None:
        if cost is not None:
            self._log.append(cost, False, model, provider)
        elif self._price is None and not self._is_paid:
            return
        elif self._price is not None and tokens > 0:
            self._log.append(tokens * self._price, True, model, provider)
        elif self._price is None:
            raise MissingCost("a paid reply carries no usage.cost and no price is configured")
        else:
            raise MissingCost("a paid reply carries no usage.cost and no token usage to price")
