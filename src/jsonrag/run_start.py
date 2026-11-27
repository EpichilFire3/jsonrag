"""The free run-start checks, run before the first paid call and again on every resume: corpus verification, a credit
balance of at least the remaining cap, and the embedding drift check (.epf3/spec/p3-agent-card.md, requirements 41, 47
and 51)."""

import os
import random
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import numpy as np

from jsonrag.contracts import Frozen, InputMode
from jsonrag.embedding_cache import make_cache_key
from jsonrag.protocols import Embedder, EmbeddingCache
from jsonrag.stage_limits import PauseReason, RunPaused, StageLimits, wall_clock_limit

DRIFT_COSINE = 0.9999
DRIFT_SAMPLE = 50


class RunStartFailed(Exception):
    """A run-start check failed, so the run makes no paid call; `check` names it and the message says why."""

    def __init__(self, check: str, why: str) -> None:
        super().__init__(f"run-start check {check} failed: {why}")
        self.check = check


def draw_drift_texts(texts_by_workload: Mapping[str, Sequence[str]], seed: int, count: int = DRIFT_SAMPLE) -> list[str]:
    """`count` texts drawn by seed across the workloads, taking turns so every workload is in the sample."""
    rng = random.Random(seed)
    pools = [rng.sample(texts, len(texts)) for _, texts in sorted(texts_by_workload.items())]
    drawn: list[str] = []
    for position in range(max(map(len, pools), default=0)):
        drawn += [pool[position] for pool in pools if position < len(pool)]
    return drawn[:count]


def check_drift(
    embedder: Embedder, cache: EmbeddingCache, texts: Sequence[str], mode: InputMode, stage: str = "drift check"
) -> None:
    """Re-embeds the cached `texts` and pauses the run, naming the texts that moved and by how much, when a cosine to
    its cached vector is under DRIFT_COSINE or the dimension changed. The cache key names the endpoint, not an
    immutable revision, so only a re-embedding can show the vectors changed."""
    cached = cache.get([make_cache_key(embedder, mode, text) for text in texts])
    pairs = [(text, vector) for text, vector in zip(texts, cached, strict=True) if vector is not None]
    fresh = embedder.embed([text for text, _ in pairs], mode)
    moved: list[str] = []
    for (text, old), new in zip(pairs, fresh, strict=True):
        if old.shape != new.shape:
            moved.append(f"{text[:40]!r}: dimension {old.shape[-1]} became {new.shape[-1]}")
            continue
        cosine = float(np.dot(old, new) / (np.linalg.norm(old) * np.linalg.norm(new)))
        if cosine < DRIFT_COSINE:
            moved.append(f"{text[:40]!r}: cosine {cosine:.6f}")
    if moved:
        raise RunPaused("drift", stage, "; ".join(moved))


def check_run_start(
    verify_corpus: Callable[[], Sequence[str]],
    read_balance: Callable[[], float],
    remaining_cap: float,
    run_drift_check: Callable[[], None],
) -> None:
    """Runs the checks in the card's order; `verify_corpus` returns its problems, none when it passes. Corpus and
    balance failures raise RunStartFailed; a drift pause is the drift check's RunPaused. Called at the start and
    again at every resume, before any paid call."""
    if problems := verify_corpus():
        raise RunStartFailed("corpus verification", "; ".join(problems))
    balance = read_balance()
    if balance < remaining_cap:
        raise RunStartFailed(
            "balance", f"the credit balance {balance:.2f} is below the remaining cap {remaining_cap:.2f}"
        )
    run_drift_check()


class PauseRecord(Frozen):
    """What a paused run keeps: why and where it paused, and the progress of the stage so far (rows done of rows
    total, against the stage's whole-stage projection in seconds)."""

    reason: PauseReason
    stage: str
    rows_done: int
    rows_total: int
    projection_seconds: float


def record_pause(path: Path, paused: RunPaused, rows_done: int, rows_total: int, projection_seconds: float) -> None:
    """Writes the pause record atomically, so a crash never leaves half a record. The rows themselves are the
    caller's and are untouched here."""
    record = PauseRecord(
        reason=paused.reason,
        stage=paused.stage,
        rows_done=rows_done,
        rows_total=rows_total,
        projection_seconds=projection_seconds,
    )
    scratch = path.with_suffix(path.suffix + ".tmp")
    scratch.write_text(record.model_dump_json())
    os.replace(scratch, path)


def resume_run(
    path: Path,
    verify_corpus: Callable[[], Sequence[str]],
    read_balance: Callable[[], float],
    remaining_cap: float,
    run_drift_check: Callable[[], None],
) -> StageLimits:
    """The only way back from a pause: runs the free run-start checks first, so a failed check (a drift pause
    included) raises and leaves the record in place with nothing continued. On success returns the limits of the
    stage that paused, its wall-clock limit recomputed as the projection of the rows still to do times 1.25 (a stall
    or drift pause restarts under the same recomputed limit; an unprojected stage keeps only the stall rule), and
    removes the record."""
    record = PauseRecord.model_validate_json(path.read_text())
    check_run_start(verify_corpus, read_balance, remaining_cap, run_drift_check)
    limits = StageLimits()
    if record.rows_total > 0 and record.projection_seconds > 0:
        remaining = record.projection_seconds * (record.rows_total - record.rows_done) / record.rows_total
        limits = StageLimits(wall_clock_limit(remaining))
    limits.stage = record.stage
    path.unlink()
    return limits
