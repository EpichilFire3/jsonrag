"""A step's one-time preparation in stage 2a's ceiling estimate (.spec/p2-assembly-card.md, Addendum 4, requirement 56,
as amended by Addendum 5, requirement 63; ticket #63: list cost builds each document's index once, before its queries).

The estimator times every step on a seeded sample of each document's units, 10% rounded up and at least 1, and
extrapolates a document's time by its unit count. A step may also carry a preparation, the work a document needs once
before its units (list cost's index build); its time counts once per document, not once per unit (TimedStep's and
estimate_ceiling's contract: "a document's time is its sample's mean time per unit by its unit count, plus its
one-time preparation").

The estimator is given a hand-built "list-cost" step and the test's own clock, which moves only when the step's work
runs, so no test waits for time to pass. Every unit of one document costs the same, because which units the seed
picks is not in the spec.
- d.json holds 20 units of 2 seconds each: 2 are sampled, mean 2, so 40 seconds, and its preparation 60 seconds: 100.
- e.json holds 5 units of 4 seconds each: 1 is sampled, so 20 seconds, and its preparation 60 seconds: 80.
The estimate is 180 seconds. Leaving the preparation out gives 60; folding it into the first sampled unit's time
gives 640 + 320 = 960; counting it once per unit gives 1,240 + 320 = 1,560. 120% of 180 seconds is 216 seconds, 3.6
minutes, so the ceiling is 4 minutes.
"""

import pytest

from p2_assembly.ceiling import TimedStep, estimate_ceiling

COMMIT = "6303862f4b1e0c2d9a7b5e3f1c8d6a4b2e0f9c7d"

D_UNITS = [f"d-{number:02d}" for number in range(1, 21)]
E_UNITS = ["e-1", "e-2", "e-3", "e-4", "e-5"]
UNIT_SECONDS = {**dict.fromkeys(D_UNITS, 2.0), **dict.fromkeys(E_UNITS, 4.0)}
PREPARATION_SECONDS = 60.0


class WorkClock:
    """A clock that reads the seconds of work done so far; it moves only when a unit's work or a preparation runs."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def work(self, first: str, second: str) -> None:
        """One unit of the step's work: the clock moves by the unit's cost, whichever argument names the unit."""
        self.now += UNIT_SECONDS.get(first, 0.0) + UNIT_SECONDS.get(second, 0.0)

    def prepare(self, document: str) -> None:
        """A document's one-time preparation: the clock moves 60 seconds."""
        self.now += PREPARATION_SECONDS


@pytest.fixture(scope="module")
def prepared_record():
    """The record the estimator writes for the hand-built step with a preparation."""
    clock = WorkClock()
    steps = [
        TimedStep(
            name="list-cost",
            units={"d.json": D_UNITS, "e.json": E_UNITS},
            run=clock.work,
            prepare=clock.prepare,
        )
    ]
    reported = []
    return estimate_ceiling(steps, COMMIT, clock=clock, report=reported.append)


def test_estimate_counts_a_documents_preparation_once_beside_its_extrapolated_units(prepared_record):
    assert prepared_record.estimate_seconds == pytest.approx(180.0)


def test_ceiling_of_an_estimate_with_preparation_is_120_percent_rounded_up_to_the_whole_minute(prepared_record):
    assert prepared_record.ceiling_minutes == 4


def test_preparation_leaves_each_documents_sample_size_at_10_percent_of_its_units(prepared_record):
    assert {document: len(units) for document, units in prepared_record.sample["list-cost"].items()} == {
        "d.json": 2,
        "e.json": 1,
    }
