"""The stage 2a estimator stops on its own projection, and prints a line for each unit it times
(.spec/p2-assembly-card.md, Addendum 9, requirements 82 and 82a).

After each unit, the estimator extrapolates from the units already timed alone: each step's time per document scaled
by that document's count of the step's units, units not yet timed adding nothing, so this is a lower bound on the
final estimate. When 120% of that lower bound exceeds stage 2a's 300-minute maximum (Addendum 12, requirement 91),
the estimator stops, writes no ceiling and names the steps timed so far, without timing the remaining units.
Requirement 91's Given: units timed so far that extrapolate to 255 minutes put 120% at 306, above 300. A lower bound
of exactly 250 minutes puts 120% at 300, which does not exceed the maximum; 251 minutes puts it at 301.2, which does.

The estimator is given a hand-built "tables" step and the test's own clock, which moves only when a unit's work runs.
Every document holds 10 units, so its seeded 10% sample is one unit and its extrapolation is that unit's cost times
10. Which document the estimator times first is not in the spec, so each case is built to hold in any order:
- The stop: three documents of 765-second units (7,650 seconds, 127.5 minutes each). Whichever two are timed first,
  the lower bound after the second is 255 minutes, and the third is left untimed. With 753-second units the lower
  bound after the second is 251 minutes.
- At the maximum: a.json of 1,500-second units (15,000 seconds, 250 minutes) and b.json and c.json of units that cost
  nothing. The lower bound never passes 250 minutes, so the estimator times every unit and its record holds a ceiling
  of 300 minutes.

A progress line is observed through the clock: time moves only during a unit's work, so the distinct non-zero clock
readings at which the estimator prints are one per unit it timed, whatever the line says. a.json holds 20 units of 1
second (2 sampled) and b.json 10 units of 10 seconds (1 sampled): three units in all, 120 seconds estimated.
"""

import pytest

from p2_assembly.ceiling import EstimatorStopped, TimedStep, estimate_ceiling

COMMIT = "6303862f4b1e0c2d9a7b5e3f1c8d6a4b2e0f9c7d"


def units_of(document, count):
    """`count` unit names of a document, unique across documents."""
    return [f"{document}-unit-{number:02d}" for number in range(1, count + 1)]


THREE_DOCUMENTS = {document: units_of(document, 10) for document in ("a.json", "b.json", "c.json")}
EVERY_UNIT = {unit for units in THREE_DOCUMENTS.values() for unit in units}

PROGRESS_DOCUMENTS = {"a.json": units_of("a.json", 20), "b.json": units_of("b.json", 10)}
PROGRESS_SECONDS = {
    **dict.fromkeys(PROGRESS_DOCUMENTS["a.json"], 1.0),
    **dict.fromkeys(PROGRESS_DOCUMENTS["b.json"], 10.0),
}

AT_THE_MAXIMUM_SECONDS = {
    **dict.fromkeys(THREE_DOCUMENTS["a.json"], 1500.0),
    **dict.fromkeys(THREE_DOCUMENTS["b.json"], 0.0),
    **dict.fromkeys(THREE_DOCUMENTS["c.json"], 0.0),
}

OVER_THE_MAXIMUM = [
    pytest.param(765.0, id="lower-bound-255-minutes"),
    pytest.param(753.0, id="lower-bound-251-minutes"),
]


class StepWork:
    """A clock and a step's work: each unit's work moves the clock by that unit's cost and keeps the names it was
    given, so the units timed can be read back whichever argument names the unit."""

    def __init__(self, seconds) -> None:
        self.seconds = seconds
        self.now = 0.0
        self.names = set()

    def __call__(self) -> float:
        return self.now

    def work(self, first: str, second: str) -> None:
        self.names.update((first, second))
        self.now += self.seconds.get(first, 0.0) + self.seconds.get(second, 0.0)


def estimate(work, documents):
    """The estimator over one "tables" step of the documents given, timed on work's clock."""
    steps = [TimedStep(name="tables", units=documents, run=work.work)]
    reported = []
    return estimate_ceiling(steps, COMMIT, clock=work, report=reported.append)


@pytest.mark.parametrize("unit_seconds", OVER_THE_MAXIMUM)
def test_estimator_stops_when_120_percent_of_its_lower_bound_exceeds_the_maximum(unit_seconds):
    work = StepWork(dict.fromkeys(EVERY_UNIT, unit_seconds))
    with pytest.raises(EstimatorStopped):
        estimate(work, THREE_DOCUMENTS)


@pytest.mark.parametrize("unit_seconds", OVER_THE_MAXIMUM)
def test_estimator_stop_leaves_the_remaining_units_untimed(unit_seconds):
    # Two of the three sampled units are timed; the stop comes before the third.
    work = StepWork(dict.fromkeys(EVERY_UNIT, unit_seconds))
    with pytest.raises(EstimatorStopped):
        estimate(work, THREE_DOCUMENTS)
    assert len(work.names & EVERY_UNIT) == 2


def test_estimator_stop_names_the_steps_timed():
    work = StepWork(dict.fromkeys(EVERY_UNIT, 765.0))
    with pytest.raises(EstimatorStopped, match="tables"):
        estimate(work, THREE_DOCUMENTS)


def test_estimator_goes_on_when_120_percent_of_its_lower_bound_equals_the_maximum():
    work = StepWork(AT_THE_MAXIMUM_SECONDS)
    assert estimate(work, THREE_DOCUMENTS).ceiling_minutes == 300


def test_estimator_prints_a_progress_line_for_each_unit_it_times():
    work = StepWork(PROGRESS_SECONDS)
    printed_at = []
    steps = [TimedStep(name="tables", units=PROGRESS_DOCUMENTS, run=work.work)]
    estimate_ceiling(steps, COMMIT, clock=work, report=lambda _line: printed_at.append(work.now))
    assert len({now for now in printed_at if now > 0.0}) == 3
