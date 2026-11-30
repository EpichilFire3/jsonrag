"""Data contracts of the evaluation package, versioned on the product's terms."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from jsonrag.contracts import Contract, Frozen, Sha256


class FailedCell(Frozen):
    """A cell still failing after its retries, with the provider's error."""

    cell: str
    error: str


class RunManifest(Contract):
    """What a recorded run ran on and how it ended."""

    schema_version: str = "1.0.0"
    commit: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")] = Field(
        description="HEAD when the run started."
    )
    schema_versions: dict[str, str] = Field(description="By contract name.")
    corpus_digest: Sha256 = Field(description="Of the corpus checksum list, SHA256SUMS.")
    model_revisions: dict[str, str] = Field(description="By model id.")
    config: str = Field(description="The run configuration file as run, verbatim.")
    cost_usd: float = Field(ge=0, description="Total of the run's cost log.")
    credit_before: float = Field(description="OpenRouter credit balance.")
    credit_after: float = Field(description="OpenRouter credit balance.")
    diagnostics: dict[str, dict[str, int]] = Field(description="Counts by document, then by code.")
    status: Literal["complete", "partial", "stopped"]
    failed_cells: tuple[FailedCell, ...] = ()


CONTRACTS = (RunManifest,)
SCHEMAS = Path(__file__).with_name("schemas")
