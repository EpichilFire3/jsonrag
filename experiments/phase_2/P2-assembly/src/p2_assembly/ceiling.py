"""Stage 2a's measured wall-clock ceiling (the P2-assembly spec, requirements 56 and 63): each step of the stage is run on a
10% sample of its own units, the time is extrapolated by each document's unit count, and the ceiling is 120% of the
total, rounded up to the whole minute. The estimate is written as a record the stage reads its ceiling from.

Requirements 81 to 82a: the record holds stage 2a's maximum beside the ceiling, a ceiling above it is refused, and the
estimator stops, with no ceiling, once 120% of the lower bound its timed units already give exceeds the maximum.

A later step joins by being a `TimedStep` in the estimator's list and a name in `STAGE_2A_STEPS`."""

import json
import math
import random
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from p2_assembly.stage_limits import STAGE_2A_MAXIMUM_MINUTES

SEED = 20261109
SAMPLE_PERCENT = 10
HEADROOM = 1.2
TABLES_STEP = "tables"
FIELDS_STEP = "field-reachability"
LIST_INDEX_STEP = "list-index"  # one unit per document: the build of its list-cost index
LIST_COST_STEP = "list-cost"
# Every step stage 2a runs; the record must have timed each of them.
STAGE_2A_STEPS = (TABLES_STEP, FIELDS_STEP, LIST_INDEX_STEP, LIST_COST_STEP)


class TimedStep(NamedTuple):
    """A step of the stage: `units` maps each document to the units the step iterates over there, `run` does the
    step's work on one unit of one document."""

    name: str
    units: Mapping[str, Sequence[str]]
    run: Callable[[str, str], None]


class CeilingError(Exception):
    """Stage 2a has no usable ceiling record; the message names what is missing."""


class EstimatorStopped(Exception):
    """The units timed so far already put 120% of their lower bound above stage 2a's maximum (requirement 82a)."""


@dataclass(frozen=True)
class CeilingRecord:
    estimate_seconds: float
    ceiling_minutes: int
    steps: tuple[str, ...]  # the steps that were timed
    sample: Mapping[str, Mapping[str, Sequence[str]]]  # per step, per document, the units timed
    commit: str
    maximum_minutes: int = STAGE_2A_MAXIMUM_MINUTES
    step_seconds: Mapping[str, float] = field(default_factory=dict)  # each step's extrapolated time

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


def describe_projection(step_seconds: Mapping[str, float], ceiling: int, maximum: int) -> str:
    """Each step's projected minutes, the ceiling and the maximum (requirement 81)."""
    steps = "".join(f"\n  {name}: {seconds / 60:.1f} min" for name, seconds in step_seconds.items())
    return f"stage 2a's projection:{steps}\n  ceiling: {ceiling} min\n  maximum: {maximum} min"


def estimate_ceiling(
    steps: Sequence[TimedStep],
    commit: str,
    clock: Callable[[], float] = time.perf_counter,
    report: Callable[[str], None] = print,
) -> CeilingRecord:
    """Time every step on its sample and extrapolate: a document's time is its sample's mean time per unit by its
    unit count. Each unit's end is reported. After each, the extrapolation of the units timed so far is a lower bound
    on the final estimate (what is not yet timed adds nothing); when 120% of it exceeds the maximum, EstimatorStopped
    is raised naming the steps timed, with the rest untimed. The last unit's end is not checked: the estimate is then
    final, and the record holds it for the preflight to judge."""
    step_seconds: dict[str, float] = {}
    sample: dict[str, dict[str, list[str]]] = {}
    untimed = sum(len(draw_sample(units)) for step in steps for units in step.units.values())
    for step in steps:
        sample[step.name] = {}
        step_total = 0.0
        for document, units in step.units.items():
            drawn = draw_sample(units)
            sample[step.name][document] = drawn
            started = clock()
            for number, unit in enumerate(drawn, 1):
                unit_started = clock()
                step.run(document, unit)
                report(
                    f"ceiling: {step.name} {document} unit {number}/{len(drawn)} {unit}: {clock() - unit_started:.1f} s"
                )
                untimed -= 1
                # With every unit timed there is no estimate left to spare: the record is written and its ceiling judged.
                if not untimed:
                    continue
                bound = sum(step_seconds.values()) + step_total + (clock() - started) / number * len(units)
                if ceiling_minutes(bound) > STAGE_2A_MAXIMUM_MINUTES:
                    timed = ", ".join([*step_seconds, step.name])
                    raise EstimatorStopped(
                        f"the estimator stopped: steps timed {timed}; lower bound {bound / 60:.1f} min, 120% of it "
                        f"above the maximum of {STAGE_2A_MAXIMUM_MINUTES} min"
                    )
            if drawn:
                step_total += (clock() - started) / len(drawn) * len(units)
        report(f"ceiling: step {step.name} extrapolates {step_total:.1f} s")
        step_seconds[step.name] = step_total
    total = sum(step_seconds.values())
    return CeilingRecord(
        total, ceiling_minutes(total), tuple(step_seconds), sample, commit, STAGE_2A_MAXIMUM_MINUTES, step_seconds
    )


def write_record(record: CeilingRecord, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "estimate_seconds": record.estimate_seconds,
        "ceiling_minutes": record.ceiling_minutes,
        "steps": list(record.steps),
        "sample": record.sample,
        "commit": record.commit,
        "maximum_minutes": record.maximum_minutes,
        "step_seconds": record.step_seconds,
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
            int(body["maximum_minutes"]),
            body["step_seconds"],
        )
    except (ValueError, KeyError, TypeError) as error:
        raise CeilingError(f"ceiling record at {path} is unreadable ({type(error).__name__}: {error})") from error
    if record.ceiling_minutes > STAGE_2A_MAXIMUM_MINUTES:
        raise CeilingError(
            f"ceiling record at {path} is above stage 2a's maximum\n"
            + describe_projection(record.step_seconds, record.ceiling_minutes, STAGE_2A_MAXIMUM_MINUTES)
        )
    missing = [step for step in required if step not in record.steps]
    if missing:
        raise CeilingError(f"ceiling record at {path} did not time: {', '.join(missing)}")
    return record
