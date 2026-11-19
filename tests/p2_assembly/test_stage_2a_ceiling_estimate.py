"""Stage 2a's ceiling and the record it is read from (.spec/p2-assembly-card.md, Addendum 4, requirement 56).

Stage 2a's ceiling is 120% of an estimator's extrapolation, rounded up to the whole minute. The estimator times each
step on a seeded sample of its units (seed 20261109, up to 30 units per document, all of them when there are fewer)
and extrapolates per document by unit count: a document's time is its sample's mean time per unit by its unit count.
The estimate, the ceiling, the steps timed, the sample and the commit are written to a record, and a record that is
missing, unreadable or did not time a required step is refused with an error naming what is missing.

The estimator is given hand-built steps and the test's own clock, which moves only when a step's work runs: each
unit costs the seconds in UNIT_SECONDS, so no test waits for time to pass.
- "tables" has two documents. a.json holds 4 units costing 1, 2, 3 and 6 seconds: all are sampled, mean 3, so 12
  seconds. b.json holds 60 units of 5 seconds each: 30 are sampled, mean 5, so 300 seconds (150 if the sample were
  not extrapolated).
- "references" has one document, c.json, of 5 units of 12 seconds each: 60 seconds.
The stage runs both steps, so the estimate is 372 seconds; 120% is 446.4 seconds, 7.44 minutes, so the ceiling is 8
minutes.
"""

import pytest

from p2_assembly.ceiling import (
    SEED,
    CeilingError,
    CeilingRecord,
    TimedStep,
    ceiling_minutes,
    draw_sample,
    estimate_ceiling,
    read_ceiling,
    write_record,
)

COMMIT = "6303862f4b1e0c2d9a7b5e3f1c8d6a4b2e0f9c7d"

A_UNITS = ["a-1", "a-2", "a-3", "a-4"]
B_UNITS = [f"b-{number:02d}" for number in range(1, 61)]
C_UNITS = ["c-1", "c-2", "c-3", "c-4", "c-5"]
UNITS = {"a.json": A_UNITS, "b.json": B_UNITS, "c.json": C_UNITS}
UNIT_SECONDS = {
    "a-1": 1.0,
    "a-2": 2.0,
    "a-3": 3.0,
    "a-4": 6.0,
    **dict.fromkeys(B_UNITS, 5.0),
    **dict.fromkeys(C_UNITS, 12.0),
}

ONE_HUNDRED = [f"op-{number:03d}" for number in range(100)]


class WorkClock:
    """A clock that reads the seconds of work done so far; it moves only when a unit's work runs."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def work(self, first: str, second: str) -> None:
        """One unit of a step's work: the clock moves by the unit's cost, whichever argument names the unit."""
        self.now += UNIT_SECONDS.get(first, 0.0) + UNIT_SECONDS.get(second, 0.0)


@pytest.fixture(scope="module")
def estimated_record():
    """The record the estimator writes for the two hand-built steps."""
    clock = WorkClock()
    steps = [
        TimedStep(name="tables", units={"a.json": A_UNITS, "b.json": B_UNITS}, run=clock.work),
        TimedStep(name="references", units={"c.json": C_UNITS}, run=clock.work),
    ]
    reported = []
    return estimate_ceiling(steps, COMMIT, clock=clock, report=reported.append)


def hand_record(steps):
    """A record written by hand: 312 seconds estimated, an 8-minute ceiling, the steps given."""
    return CeilingRecord(
        estimate_seconds=312.0,
        ceiling_minutes=8,
        steps=steps,
        sample={"tables": {"a.json": ["a-1", "a-2", "a-3", "a-4"], "b.json": ["b-07", "b-19", "b-42"]}},
        commit=COMMIT,
    )


@pytest.mark.parametrize(
    ("estimate_seconds", "minutes"),
    [
        pytest.param(3000.0, 60, id="fifty-minutes-gives-sixty"),
        pytest.param(2950.0, 59, id="product-on-a-whole-minute-stays"),
        pytest.param(3001.0, 61, id="a-second-more-rounds-up"),
        pytest.param(600.0, 12, id="ten-minutes-gives-twelve"),
        pytest.param(610.0, 13, id="part-of-a-minute-rounds-up"),
        pytest.param(1.0, 1, id="one-second-gives-one-minute"),
    ],
)
def test_ceiling_is_120_percent_of_the_estimate_rounded_up_to_the_whole_minute(estimate_seconds, minutes):
    assert ceiling_minutes(estimate_seconds) == minutes


@pytest.mark.parametrize(
    "count",
    [
        pytest.param(0, id="no-units"),
        pytest.param(1, id="one-unit"),
        pytest.param(29, id="one-under-the-sample-size"),
        pytest.param(30, id="the-sample-size"),
    ],
)
def test_sample_holds_every_unit_of_a_document_with_at_most_30(count):
    units = ONE_HUNDRED[:count]
    assert sorted(draw_sample(units)) == units


@pytest.mark.parametrize(
    "count",
    [
        pytest.param(31, id="one-over-the-sample-size"),
        pytest.param(100, id="many-over-the-sample-size"),
    ],
)
def test_sample_of_a_document_with_more_than_30_units_is_30_of_its_units(count):
    units = ONE_HUNDRED[:count]
    sample = draw_sample(units)
    assert (len(sample), len(set(sample)), set(sample) <= set(units)) == (30, 30, True)


def test_sample_draw_is_repeatable():
    assert draw_sample(ONE_HUNDRED) == draw_sample(list(ONE_HUNDRED))


def test_sample_seed_is_the_card_seed():
    assert SEED == 20261109


def test_estimate_extrapolates_each_document_by_its_unit_count(estimated_record):
    assert estimated_record.estimate_seconds == pytest.approx(372.0)


def test_ceiling_record_holds_120_percent_of_the_estimate_in_whole_minutes(estimated_record):
    assert estimated_record.ceiling_minutes == 8


def test_ceiling_record_names_every_step_it_timed(estimated_record):
    assert sorted(estimated_record.steps) == ["references", "tables"]


def test_ceiling_record_holds_each_documents_sample_size(estimated_record):
    assert {
        step: {document: len(units) for document, units in documents.items()}
        for step, documents in estimated_record.sample.items()
    } == {"tables": {"a.json": 4, "b.json": 30}, "references": {"c.json": 5}}


def test_ceiling_record_samples_are_drawn_from_each_documents_units(estimated_record):
    assert {
        document: set(units) <= set(UNITS[document])
        for documents in estimated_record.sample.values()
        for document, units in documents.items()
    } == {"a.json": True, "b.json": True, "c.json": True}


def test_ceiling_record_holds_the_commit_given(estimated_record):
    assert estimated_record.commit == COMMIT


def test_ceiling_seconds_is_the_ceiling_in_minutes_times_60():
    assert hand_record(("tables",)).ceiling_seconds == pytest.approx(480.0)


def test_written_record_reads_back_as_the_same_record(tmp_path):
    path = tmp_path / "ceiling.json"
    write_record(hand_record(("tables",)), path)
    record = read_ceiling(path, required=("tables",))
    sample = {
        step: {document: sorted(units) for document, units in documents.items()}
        for step, documents in record.sample.items()
    }
    assert (record.estimate_seconds, record.ceiling_minutes, tuple(record.steps), sample, record.commit) == (
        312.0,
        8,
        ("tables",),
        {"tables": {"a.json": ["a-1", "a-2", "a-3", "a-4"], "b.json": ["b-07", "b-19", "b-42"]}},
        COMMIT,
    )


def test_reading_a_missing_record_is_a_ceiling_error(tmp_path):
    with pytest.raises(CeilingError):
        read_ceiling(tmp_path / "no-such-record.json", required=("tables",))


def test_reading_an_unreadable_record_is_a_ceiling_error(tmp_path):
    path = tmp_path / "ceiling.json"
    path.write_text("not a ceiling record {\n", encoding="utf-8")
    with pytest.raises(CeilingError):
        read_ceiling(path, required=("tables",))


def test_reading_a_record_that_did_not_time_a_required_step_names_the_step(tmp_path):
    path = tmp_path / "ceiling.json"
    write_record(hand_record(("tables",)), path)
    with pytest.raises(CeilingError, match="references"):
        read_ceiling(path, required=("tables", "references"))
