"""The run's cost log and the OpenRouter credit balance. Spec requirements 23 and 40."""
import threading
import time
from pathlib import Path

from pydantic import BaseModel

from jsonrag.remote import send_json

HEADER = "timestamp\tcost_usd\n"


class SpendCapReached(Exception):
    def __init__(self, cap: float, logged: float):
        super().__init__(f"spend cap {cap} reached: logged total {logged}")
        self.cap = cap
        self.logged = logged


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

    def record(self, cost: float) -> None:
        with self._lock:
            with self.path.open("a") as log:
                log.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')}\t{cost:.8f}\n")
            self.total += cost
            self.check()


class _Credits(BaseModel):
    total_credits: float
    total_usage: float


class _CreditReply(BaseModel):
    data: _Credits


def read_credit(base_url: str, api_key: str) -> float:
    """The OpenRouter credit still unspent."""
    reply = _CreditReply.model_validate(send_json(f"{base_url.rstrip('/')}/credits", api_key))
    return reply.data.total_credits - reply.data.total_usage
