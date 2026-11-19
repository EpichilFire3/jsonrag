"""Stage 2a's measured wall-clock ceiling (the P2-assembly spec, requirements 56 and 63): each step of the stage is run on a
10% sample of its own units, the time is extrapolated by each document's unit count, and the ceiling is 120% of the
total, rounded up to the whole minute. The estimate is written as a record the stage reads its ceiling from.

A later step joins by being a `TimedStep` in the estimator's list and a name in `STAGE_2A_STEPS`."""

import json
import math
import random
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

SEED = 20261109
SAMPLE_PERCENT = 10
HEADROOM = 1.2
TABLES_STEP = "tables"
FIELDS_STEP = "field-reachability"
LIST_COST_STEP = "list-cost"
# Every step stage 2a runs; the record must have timed each of them.
STAGE_2A_STEPS = (TABLES_STEP, FIELDS_STEP, LIST_COST_STEP)


class TimedStep(NamedTuple):
    """A step of the stage: `units` maps each document to the units the step iterates over there, `run` does the
    step's work on one unit of one document. `prepare`, when given, does the work a document needs once before its
    units, and its time counts once per document, not once per unit."""

    name: str
    units: Mapping[str, Sequence[str]]
    run: Callable[[str, str], None]
    prepare: Callable[[str], None] | None = None


class CeilingError(Exception):
    """Stage 2a has no usable ceiling record; the message names what is missing."""


@dataclass(frozen=True)
class CeilingRecord:
    estimate_seconds: float
    ceiling_minutes: int
    steps: tuple[str, ...]  # the steps that were timed
    sample: Mapping[str, Mapping[str, Sequence[str]]]  # per step, per document, the units timed
    commit: str

    @property
    def ceiling_seconds(self) -> float:
        return self.ceiling_minutes * 60.0


def ceiling_minutes(estimate_seconds: float) -> int:
    """120% of the estimate in whole minutes, rounded up (the product is rounded first: 50 minutes gives 60)."""
    return math.ceil(round(estimate_seconds * HEADROOM / 60, 9))


def draw_sample(units: Sequence[str]) -> list[str]:
    """SAMPLE_PERCENT of the units, rounded up and at least 1, drawn with the seed (requirement 63)."""
    ordered = sorted(units)
    size = -(-len(ordered) * SAMPLE_PERCENT // 100)
    return random.Random(SEED).sample(ordered, size)


def current_commit() -> str:
    result = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True, timeout=30)
    return result.stdout.strip()


def estimate_ceiling(
    steps: Sequence[TimedStep],
    commit: str,
    clock: Callable[[], float] = time.perf_counter,
    report: Callable[[str], None] = print,
) -> CeilingRecord:
    """Time every step on its sample and extrapolate: a document's time is its sample's mean time per unit by its
    unit count, plus its one-time preparation."""
    total = 0.0
    sample: dict[str, dict[str, list[str]]] = {}
    for step in steps:
        sample[step.name] = {}
        step_total = 0.0
        for document, units in step.units.items():
            drawn = draw_sample(units)
            sample[step.name][document] = drawn
            if not drawn:
                continue
            started = clock()
            if step.prepare:
                step.prepare(document)
                step_total += clock() - started
                started = clock()
            for unit in drawn:
                step.run(document, unit)
            step_total += (clock() - started) / len(drawn) * len(units)
        report(f"ceiling: step {step.name} extrapolates {step_total:.1f} s")
        total += step_total
    return CeilingRecord(total, ceiling_minutes(total), tuple(step.name for step in steps), sample, commit)


def write_record(record: CeilingRecord, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "estimate_seconds": record.estimate_seconds,
        "ceiling_minutes": record.ceiling_minutes,
        "steps": list(record.steps),
        "sample": record.sample,
        "commit": record.commit,
    }
    path.write_text(json.dumps(body, indent=2) + "\n")


def read_ceiling(path: Path, required: Sequence[str] = STAGE_2A_STEPS) -> CeilingRecord:
    """The record at path. A missing or unreadable record, or one that did not time every required step, is a
    CeilingError naming what is missing."""
    if not path.is_file():
        raise CeilingError(f"no ceiling record at {path}: run the estimator first")
    try:
        body = json.loads(path.read_text())
        record = CeilingRecord(
            float(body["estimate_seconds"]),
            int(body["ceiling_minutes"]),
            tuple(body["steps"]),
            body["sample"],
            str(body["commit"]),
        )
    except (ValueError, KeyError, TypeError) as error:
        raise CeilingError(f"ceiling record at {path} is unreadable ({type(error).__name__}: {error})") from error
    missing = [step for step in required if step not in record.steps]
    if missing:
        raise CeilingError(f"ceiling record at {path} did not time: {', '.join(missing)}")
    return record
