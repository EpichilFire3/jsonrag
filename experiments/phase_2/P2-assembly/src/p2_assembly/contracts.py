"""Data contracts of the P2-assembly experiment, versioned on the product's terms."""

from pathlib import Path

from jsonrag.contracts import Frozen
from jsonrag_eval.contracts import RunManifest


class Served(Frozen):
    model: str
    pinned_provider: str
    provider: str
    rows: int


class Manifest(RunManifest):
    """The contract manifest of the recorded P2 run, with what this run adds. `was_clean` and `is_reachable` are None
    for a rehearsal, which does not check the tree; `credit_after` is the closing balance, or the opening one when it
    could not be read (`balance_read_at` None) or the run paused (`has_settled` false). A paused run's status is the
    contract's partial."""

    schema_version: str = "1.0.0"
    is_rehearsal: bool
    was_clean: bool | None
    is_reachable: bool | None
    integration_branch: str
    stage: str  # the stage the run ended in
    reason: str
    cap_usd: float
    balance_read_at: str | None
    has_settled: bool  # two reads of the closing balance agreed
    balance_gap_usd: float | None  # what the balance fell by, less the logged cost
    served: list[Served]
    mismatched_rows: int  # stage 2b rows served by another provider than the pin


CONTRACTS = (Manifest,)
SCHEMAS = Path(__file__).with_name("schemas")
