"""Recorded and scratch runs: when a run may record, and the manifest every recorded run leaves."""

import hashlib
import subprocess
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from jsonrag.contracts import CONTRACTS as PRODUCT_CONTRACTS
from jsonrag.contracts import Contract, Diagnostic, Frozen
from jsonrag.protocols import VERSIONS as PROTOCOL_VERSIONS
from jsonrag_eval.contracts import CONTRACTS as EVALUATION_CONTRACTS
from jsonrag_eval.contracts import FailedCell, RunManifest

INTEGRATION_BRANCH = "development"
CORPUS_CHECKSUMS = Path("eval/corpus/SHA256SUMS")


class RunRefused(Exception):
    """A recorded run that may not start; the message names every condition that failed."""


class RunPermit(Frozen):
    """Proof that check_recordable passed, carrying the commit the run starts from and the versions of the
    experiment's own contracts it checked."""

    commit: str
    schema_versions: Mapping[str, str] = {}


class RunEnd(Frozen):
    """What a run knows when it ends, from the cells, the cost log and the credit balance."""

    config: str
    model_revisions: Mapping[str, str]
    cost_usd: float
    credit_before: float
    credit_after: float
    diagnostics: tuple[Diagnostic, ...]
    tables: Mapping[str, str]
    failed_cells: tuple[FailedCell, ...] = ()
    stopped: bool = False


def read_contract_versions(contracts: Sequence[type[Contract]] = ()) -> dict[str, str]:
    """Version of each contract the run depends on, by name: every data contract, the three frozen
    protocols and the experiment's own contracts given. The retriever, filter, partition and text
    builder contracts stay provisional."""
    data = {
        c.__name__: c.model_fields["schema_version"].default
        for c in (*PRODUCT_CONTRACTS, *EVALUATION_CONTRACTS, *contracts)
    }
    return data | {protocol.__name__: version for protocol, version in PROTOCOL_VERSIONS.items()}


def _git(repo: Path, *args: str, accepted: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess[str]:
    """Any exit code outside `accepted` raises: a failed git command is never read as an answer."""
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=60, check=False)
    if done.returncode not in accepted:
        raise subprocess.CalledProcessError(done.returncode, done.args, done.stdout, done.stderr)
    return done


def check_recordable(repo: Path, contracts: Sequence[type[Contract]] = (), outputs: Path | None = None) -> RunPermit:
    """The permit to record a run from HEAD, or RunRefused naming each failed condition. contracts are
    the experiment's own data contracts: one still at 0.x refuses the run as a frozen-tier one does,
    and the manifest lists their versions. outputs is a directory a run being resumed has already written
    into: what it holds does not make the tree dirty."""
    failed = []
    pathspec = ["--", ".", f":(exclude){outputs.resolve().relative_to(repo.resolve())}"] if outputs else []
    if _git(repo, "status", "--porcelain", *pathspec).stdout.strip():
        failed.append("the working tree is dirty")
    # The remote-tracking ref is the shared truth; a clone with no remote falls back to the local branch.
    integration = next(
        (
            ref
            for ref in (f"origin/{INTEGRATION_BRANCH}", INTEGRATION_BRANCH)
            if _git(repo, "rev-parse", "--verify", "--quiet", ref, accepted=(0, 1)).returncode == 0
        ),
        None,
    )
    if integration is None:
        failed.append(f"{INTEGRATION_BRANCH} resolves neither as origin/{INTEGRATION_BRANCH} nor locally")
    elif _git(repo, "merge-base", "--is-ancestor", "HEAD", integration, accepted=(0, 1)).returncode == 1:
        failed.append(f"HEAD is not reachable from {integration}")
    versions = read_contract_versions(contracts)
    failed += [
        f"contract {name} is at {version}, still 0.x" for name, version in versions.items() if version.startswith("0.")
    ]
    if failed:
        raise RunRefused("recorded run refused: " + "; ".join(failed))
    return RunPermit(
        commit=_git(repo, "rev-parse", "HEAD").stdout.strip(),
        schema_versions={contract.__name__: versions[contract.__name__] for contract in contracts},
    )


def build_manifest(repo: Path, end: RunEnd, permit: RunPermit) -> RunManifest:
    """The contract manifest of a run that ended as `end` says, from the commit the permit names. A run that failed
    cells and was then stopped by the cap is `stopped`, with its failed cells listed."""
    status = "stopped" if end.stopped else "partial" if end.failed_cells else "complete"
    counts: dict[str, Counter[str]] = {}
    for diagnostic in end.diagnostics:
        counts.setdefault(diagnostic.document, Counter())[diagnostic.code] += 1
    return RunManifest(
        commit=permit.commit,
        schema_versions=read_contract_versions() | dict(permit.schema_versions),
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


def write_manifest(directory: Path, manifest: RunManifest) -> None:
    (directory / "manifest.json").write_text(manifest.model_dump_json(indent=2) + "\n")


def finish_run(repo: Path, directory: Path, end: RunEnd, permit: RunPermit | None) -> RunManifest | None:
    """Write what a recorded run owes (permit from check_recordable), and nothing for a scratch run
    (permit None). A run writes the finished cells' tables and its manifest, whether complete, partial
    or stopped, and never a verdict: VERDICT.md is written after the R analysis, by the P1 member, and
    only for a complete run."""
    if permit is None:
        return None
    manifest = build_manifest(repo, end, permit)
    (directory / "results").mkdir(parents=True, exist_ok=True)
    for cell, table in end.tables.items():
        (directory / "results" / f"{cell}.tsv").write_text(table)
    write_manifest(directory, manifest)
    return manifest
