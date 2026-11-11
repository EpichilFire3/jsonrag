"""Recorded and scratch runs: when a run may record, and the manifest every recorded run leaves."""
import hashlib
import subprocess
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from jsonrag.contracts import CONTRACTS as PRODUCT_CONTRACTS
from jsonrag.contracts import Diagnostic
from jsonrag.protocols import VERSIONS as PROTOCOL_VERSIONS

from jsonrag_eval.contracts import CONTRACTS as EVALUATION_CONTRACTS
from jsonrag_eval.contracts import FailedCell, RunManifest

INTEGRATION_BRANCH = "development"
CORPUS_CHECKSUMS = Path("eval/corpus/SHA256SUMS")


class RunRefused(Exception):
    """A recorded run that may not start; the message names every condition that failed."""


@dataclass(frozen=True)
class RunEnd:
    """What a run knows when it ends, from the cells, the cost log and the credit balance."""

    commit: str
    config: str
    model_revisions: Mapping[str, str]
    cost_usd: float
    credit_before: float
    credit_after: float
    diagnostics: Iterable[Diagnostic]
    tables: Mapping[str, str]
    failed_cells: tuple[FailedCell, ...] = ()
    stopped: bool = False
    verdict: str | None = None


def frozen_versions() -> dict[str, str]:
    """Version of each contract the run depends on, by name: every data contract and the three
    frozen protocols. The retriever, filter, partition and text builder contracts stay provisional."""
    data = {c.__name__: c.model_fields["schema_version"].default
            for c in (*PRODUCT_CONTRACTS, *EVALUATION_CONTRACTS)}
    return data | {protocol.__name__: version for protocol, version in PROTOCOL_VERSIONS.items()}


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          timeout=60)


def check_recordable(repo: Path) -> str:
    """The commit a recorded run starts from, or RunRefused naming each failed condition."""
    failed = []
    if _git(repo, "status", "--porcelain").stdout.strip():
        failed.append("the working tree is dirty")
    reachable = _git(repo, "merge-base", "--is-ancestor", "HEAD", INTEGRATION_BRANCH)
    if reachable.returncode > 1:
        raise RunRefused(f"cannot check reachability from {INTEGRATION_BRANCH}: {reachable.stderr.strip()}")
    if reachable.returncode == 1:
        failed.append(f"HEAD is not reachable from {INTEGRATION_BRANCH}")
    failed += [f"contract {name} is at {version}, still 0.x"
               for name, version in frozen_versions().items() if version.startswith("0.")]
    if failed:
        raise RunRefused("recorded run refused: " + "; ".join(failed))
    return _git(repo, "rev-parse", "HEAD").stdout.strip()


def finish_run(repo: Path, directory: Path, end: RunEnd, *, recorded: bool) -> RunManifest | None:
    """Write what a recorded run owes, and nothing for a scratch run. A stopped or partial run
    writes the finished cells' tables and its manifest, never a verdict: the decision rule needs
    every cell."""
    if not recorded:
        return None
    status = "stopped" if end.stopped else "partial" if end.failed_cells else "complete"
    counts: dict[str, Counter[str]] = {}
    for diagnostic in end.diagnostics:
        counts.setdefault(diagnostic.document, Counter())[diagnostic.code] += 1
    manifest = RunManifest(
        commit=end.commit,
        schema_versions=frozen_versions(),
        corpus_digest=hashlib.sha256((repo / CORPUS_CHECKSUMS).read_bytes()).hexdigest(),
        model_revisions=dict(end.model_revisions),
        config=end.config,
        cost_usd=end.cost_usd,
        credit_before=end.credit_before,
        credit_after=end.credit_after,
        diagnostics={document: dict(codes) for document, codes in counts.items()},
        status=status,
        failed_cells=end.failed_cells,
    )
    (directory / "results").mkdir(parents=True, exist_ok=True)
    for cell, table in end.tables.items():
        (directory / "results" / f"{cell}.tsv").write_text(table)
    (directory / "manifest.json").write_text(manifest.model_dump_json(indent=2) + "\n")
    if status == "complete" and end.verdict is not None:
        (directory / "verdict.md").write_text(end.verdict)
    return manifest


def load_manifest(path: Path) -> RunManifest:
    """Refused, naming both versions, when the manifest is at another contract version."""
    return RunManifest.model_validate_json(path.read_text())
