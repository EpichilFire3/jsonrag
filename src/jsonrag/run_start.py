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

# Addendum 7: the 3-large API answers the same text with cosines down to 0.99936 of each other, by batch and by call,
# so a moved model is read off the sample's median and a single text only fails under the floor.
DRIFT_MEDIAN = 0.9999
DRIFT_FLOOR = 0.999
DRIFT_SAMPLE = 50


class RunStartFailed(Exception):
    """A run-start check failed, so the run makes no paid call; `check` names it and the message says why."""

    def __init__(self, check: str, why: str) -> None:
        super().__init__(f"run-start check {check} failed: {why}")
        self.check = check


def draw_drift_texts(
    texts_by_workload: Mapping[str, Sequence[str]], seed: int, is_cached: Callable[[str], bool] = lambda _: True
) -> list[str]:
    """DRIFT_SAMPLE texts drawn by seed across the workloads, taking turns so every workload is in the sample. Only
    texts for which `is_cached` holds are drawn; fewer than DRIFT_SAMPLE of them fails the check, naming the
    shortfall, and nothing is dropped silently."""
    rng = random.Random(seed)
    pools = [
        rng.sample(cached, len(cached))
        for _, texts in sorted(texts_by_workload.items())
        for cached in [[text for text in texts if is_cached(text)]]
    ]
    drawn: list[str] = []
    for position in range(max(map(len, pools), default=0)):
        drawn += [pool[position] for pool in pools if position < len(pool)]
    if len(drawn) < DRIFT_SAMPLE:
        raise RunStartFailed(
            "drift sample",
            f"{len(drawn)} texts have a cached vector, {DRIFT_SAMPLE - len(drawn)} short of {DRIFT_SAMPLE}",
        )
    return drawn[:DRIFT_SAMPLE]


def check_drift(embedder: Embedder, cache: EmbeddingCache, texts: Sequence[str], mode: InputMode) -> None:
    """Re-embeds the cached `texts` and pauses the run, naming the texts that moved and by how much, when the median
    cosine to the cached vectors is under DRIFT_MEDIAN, a cosine is under DRIFT_FLOOR or the dimension changed
    (Addendum 7). The cache key names the endpoint, not an immutable revision, so only a re-embedding can show the
    vectors changed."""
    cached = cache.get([make_cache_key(embedder, mode, text) for text in texts])
    if missing := [text for text, vector in zip(texts, cached, strict=True) if vector is None]:
        raise RunStartFailed(
            "drift sample", f"{len(missing)} sampled texts have no cached vector, first {missing[0][:40]!r}"
        )
    pairs = list(zip(texts, cached, strict=True))
    fresh = embedder.embed([text for text, _ in pairs], mode)
    moved: list[str] = []
    cosines: dict[str, float] = {}
    for (text, old), new in zip(pairs, fresh, strict=True):
        if old.shape != new.shape:
            moved.append(f"{text[:40]!r}: dimension {old.shape[-1]} became {new.shape[-1]}")
            continue
        cosines[text] = float(np.dot(old, new) / (np.linalg.norm(old) * np.linalg.norm(new)))
    median = float(np.median(list(cosines.values()))) if cosines else 1.0
    if median < DRIFT_MEDIAN:
        # every text moved a little: name the median and each text under it
        moved.append(f"median cosine {median:.6f}, under {DRIFT_MEDIAN}")
        moved += [f"{text[:40]!r}: cosine {cosine:.6f}" for text, cosine in cosines.items() if cosine < DRIFT_MEDIAN]
    else:
        moved += [f"{text[:40]!r}: cosine {cosine:.6f}" for text, cosine in cosines.items() if cosine < DRIFT_FLOOR]
    if moved:
        raise RunPaused("drift", "drift check", "; ".join(moved))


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
    total, with the seconds the stage had run)."""

    reason: PauseReason
    stage: str
    rows_done: int
    rows_total: int
    elapsed_seconds: float


def record_pause(path: Path, paused: RunPaused, rows_done: int, rows_total: int, elapsed_seconds: float) -> None:
    """Writes the pause record atomically, so a crash never leaves half a record. The rows themselves are the
    caller's and are untouched here."""
    record = PauseRecord(
        reason=paused.reason,
        stage=paused.stage,
        rows_done=rows_done,
        rows_total=rows_total,
        elapsed_seconds=elapsed_seconds,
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
    """The only way back from a pause: a drift pause is terminal, so a record whose reason is drift is refused with
    nothing continued and the record and rows left in place (only ending the run is open). Otherwise runs the free
    run-start checks first, so a failed check raises and leaves the record in place. On success returns the limits of
    the stage that paused, its wall-clock limit re-projected from the pace of its rows so far: rows left x seconds
    per row so far x 1.25 (a stage with no rows done has no pace and keeps only the stall rule), and removes the
    record."""
    record = PauseRecord.model_validate_json(path.read_text())
    if record.reason == "drift":
        raise RunStartFailed("resume", "a drift pause is terminal; the run can only be ended, keeping its rows")
    check_run_start(verify_corpus, read_balance, remaining_cap, run_drift_check)
    limits = StageLimits()
    if record.rows_done > 0 and record.elapsed_seconds > 0:
        pace = record.elapsed_seconds / record.rows_done
        limits = StageLimits(wall_clock_limit(pace * (record.rows_total - record.rows_done)))
    limits.stage = record.stage
    path.unlink()
    return limits
