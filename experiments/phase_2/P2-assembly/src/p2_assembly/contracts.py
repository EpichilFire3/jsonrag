"""Data contracts of the P2-assembly experiment, versioned on the product's terms."""

from pathlib import Path
from typing import Literal

from jsonrag.contracts import Frozen
from jsonrag_eval.contracts import RunManifest


class Served(Frozen):
    model: str
    pinned_provider: str
    provider: str
    rows: int


class Manifest(RunManifest):
    """The contract manifest of the recorded P2 run, with what this run adds. `was_clean` and `is_reachable` are None
    for a rehearsal, which does not check the tree. `status` is the contract's, partial for a pause; `run_state` is what
    the run reached, paused for a pause (requirement 45). `credit_after` is the closing balance as read, with
    `balance_gap_usd` what the balance fell by less the logged cost; when the run paused, or the closing balance could
    not be read, it is the opening balance less the logged cost, with `balance_after_estimated` true, `balance_read_at`
    and `balance_gap_usd` None and `has_settled` false."""

    schema_version: str = "2.0.0"
    run_state: Literal["complete", "paused", "stopped"]
    is_rehearsal: bool
    was_clean: bool | None
    is_reachable: bool | None
    integration_branch: str
    stage: str  # the stage the run ended in
    reason: str
    cap_usd: float
    stage_2a_maximum_minutes: int  # the wall-clock maximum stage 2a's ceiling had to sit under (requirement 81)
    balance_after_estimated: bool
    balance_read_at: str | None
    has_settled: bool  # two reads of the closing balance agreed
    balance_gap_usd: float | None
    served: list[Served]
    mismatched_rows: int  # stage 2b rows served by another provider than the pin
    stage_2b_maximum_minutes: int  # the most its measured ceiling may be (requirement 81)


CONTRACTS = (Manifest,)
SCHEMAS = Path(__file__).with_name("schemas")
