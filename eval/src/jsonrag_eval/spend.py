"""The run's cost log and the OpenRouter credit balance. Spec requirements 23 and 40."""
import threading
import time
from pathlib import Path

from pydantic import BaseModel

from jsonrag.remote import send_json

HEADER = "timestamp\tcost_usd\testimated\n"


class SpendCapReached(Exception):
    def __init__(self, cap: float, logged: float):
        super().__init__(f"spend cap {cap} reached: logged total {logged}")
        self.cap = cap
        self.logged = logged


class MissingCost(Exception):
    """A paid reply carried no usage.cost and no price is configured to estimate one."""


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

    def append(self, cost: float, estimated: bool) -> None:
        with self._lock:
            with self.path.open("a") as log:
                log.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')}\t{cost:.8f}\t{int(estimated)}\n")
            self.total += cost
            self.check()

    def meter(self, price_per_token: float | None, is_paid: bool) -> "ModelMeter":
        return ModelMeter(self, price_per_token, is_paid)


class ModelMeter:
    """Logs one model's paid calls. A reply without usage.cost is logged at the configured price per
    token, marked estimated, and counts toward the cap; with no price the call fails closed. A free
    model's reply without a cost, and no configured price, logs nothing."""

    def __init__(self, log: CostLog, price_per_token: float | None, is_paid: bool):
        self._log = log
        self._price = price_per_token
        self._is_paid = is_paid

    def check(self) -> None:
        self._log.check()

    def record(self, cost: float | None, tokens: int) -> None:
        if cost is not None:
            self._log.append(cost, estimated=False)
        elif self._price is None and not self._is_paid:
            return
        elif self._price is not None and tokens > 0:
            self._log.append(tokens * self._price, estimated=True)
        else:
            raise MissingCost("a paid reply carries no usage.cost and no price is configured")


class _Credits(BaseModel):
    total_credits: float
    total_usage: float


class _CreditReply(BaseModel):
    data: _Credits


def read_credit(base_url: str, api_key: str) -> float:
    """The OpenRouter credit still unspent."""
    reply = _CreditReply.model_validate(send_json(f"{base_url.rstrip('/')}/credits", api_key))
    return reply.data.total_credits - reply.data.total_usage
