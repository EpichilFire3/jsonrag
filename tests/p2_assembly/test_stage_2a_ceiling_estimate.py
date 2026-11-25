"""Stage 2a's ceiling and the record it is read from (.spec/p2-assembly-card.md, Addendum 4, requirement 56, as
amended by Addendum 5, requirement 63).

Stage 2a's ceiling is 120% of an estimator's extrapolation, rounded up to the whole minute. The estimator times each
step on a seeded sample of its units (seed 20261109): 10% of each document's units for each step, rounded up and at
least 1 (requirement 63, in place of requirement 56's up to 30). It extrapolates per document by unit count: a
document's time is its sample's mean time per unit by its unit count. The estimate, the ceiling, the steps timed, the
sample and the commit are written to a record, and a record that is missing, unreadable or did not time a required
step is refused with an error naming what is missing.

The estimator is given hand-built steps and the test's own clock, which moves only when a step's work runs: each
unit costs the seconds in UNIT_SECONDS, so no test waits for time to pass. Every unit of one document costs the same,
because which units the seed picks is not in the spec, so a document's mean is known whichever are sampled.
- "tables" has two documents. a.json holds 4 units of 3 seconds each: 1 is sampled, mean 3, so 12 seconds. b.json
  holds 60 units of 5 seconds each: 6 are sampled, mean 5, so 300 seconds.
- "references" has one document, c.json, of 5 units of 12 seconds each: 1 is sampled, so 60 seconds.
The stage runs both steps, so the estimate is 372 seconds (45 if the sample were not extrapolated, about 361.7 if the
tables step pooled its documents' samples); 120% is 446.4 seconds, 7.44 minutes, so the ceiling is 8 minutes.

Requirement 63's Given is a "tables" step over forty-five.json, a document of 45 operations, of which 5 are timed;
beside it one.json holds a single operation, which is timed.

List cost builds a document's index once, before its queries, as a step of its own whose one unit per document is the
build (Behaviour 10). Here g.json's index build costs 60 seconds and its 20 queries 2 seconds each: the build is timed
once and scaled by its one unit, 60 seconds, and 2 of the queries are sampled, mean 2, so 40 seconds; the estimate is
100 seconds (1,240 if the build were scaled by the document's query count). 120% is 120 seconds, a ceiling of 2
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
from p2_assembly.stage_limits import STAGE_2A_MAXIMUM_MINUTES

COMMIT = "6303862f4b1e0c2d9a7b5e3f1c8d6a4b2e0f9c7d"

A_UNITS = ["a-1", "a-2", "a-3", "a-4"]
B_UNITS = [f"b-{number:02d}" for number in range(1, 61)]
C_UNITS = ["c-1", "c-2", "c-3", "c-4", "c-5"]
UNITS = {"a.json": A_UNITS, "b.json": B_UNITS, "c.json": C_UNITS}
G_INDEX = "g-index"
G_QUERIES = [f"g-query-{number:02d}" for number in range(1, 21)]
UNIT_SECONDS = {
    **dict.fromkeys(A_UNITS, 3.0),
    **dict.fromkeys(B_UNITS, 5.0),
    **dict.fromkeys(C_UNITS, 12.0),
    G_INDEX: 60.0,
    **dict.fromkeys(G_QUERIES, 2.0),
}

OPERATIONS = [f"op-{number:03d}" for number in range(101)]
ONE_HUNDRED = OPERATIONS[:100]

FORTY_FIVE = [f"get-{number:02d}" for number in range(1, 46)]
ONLY_OPERATION = "post-only"


class WorkClock:
    """A clock that reads the seconds of work done so far; it moves only when a unit's work runs."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def work(self, first: str, second: str) -> None:
        """One unit of a step's work: the clock moves by the unit's cost, whichever argument names the unit."""
        self.now += UNIT_SECONDS.get(first, 0.0) + UNIT_SECONDS.get(second, 0.0)


class TimedWork:
    """A clock and a step's work: each unit's work costs one second and the names it was given are kept, so the
    units the estimator timed can be read back whichever argument names the unit."""

    def __init__(self) -> None:
        self.now = 0.0
        self.names = set()

    def __call__(self) -> float:
        return self.now

    def work(self, first: str, second: str) -> None:
        self.names.update((first, second))
        self.now += 1.0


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


def estimate_45_and_1():
    """The estimator over a "tables" step of forty-five.json (45 operations) and one.json (1 operation): the record
    it writes and the names the step's work was given."""
    timed = TimedWork()
    steps = [
        TimedStep(
            name="tables",
            units={"forty-five.json": FORTY_FIVE, "one.json": [ONLY_OPERATION]},
            run=timed.work,
        )
    ]
    reported = []
    record = estimate_ceiling(steps, COMMIT, clock=timed, report=reported.append)
    return record, timed.names


@pytest.fixture(scope="module")
def index_and_queries_record():
    """The record the estimator writes for g.json's index build and its 20 queries, as two steps."""
    clock = WorkClock()
    steps = [
        TimedStep(name="list-index", units={"g.json": [G_INDEX]}, run=clock.work),
        TimedStep(name="list-cost", units={"g.json": G_QUERIES}, run=clock.work),
    ]
    reported = []
    return estimate_ceiling(steps, COMMIT, clock=clock, report=reported.append)


@pytest.fixture(scope="module")
def forty_five_and_one():
    """estimate_45_and_1, run once for the tests that read it."""
    return estimate_45_and_1()


def hand_record(steps):
    """A record written by hand: 312 seconds estimated, an 8-minute ceiling, the steps given."""
    return CeilingRecord(
        estimate_seconds=312.0,
        ceiling_minutes=8,
        steps=steps,
        sample={"tables": {"a.json": ["a-1", "a-2", "a-3", "a-4"], "b.json": ["b-07", "b-19", "b-42"]}},
        commit=COMMIT,
        maximum_minutes=STAGE_2A_MAXIMUM_MINUTES,
        step_seconds=dict.fromkeys(steps, 312.0),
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
        pytest.param(15000.0, 300, id="estimate-250-minutes-gives-the-300-minute-stage-2a-maximum"),
    ],
)
def test_ceiling_is_120_percent_of_the_estimate_rounded_up_to_the_whole_minute(estimate_seconds, minutes):
    assert ceiling_minutes(estimate_seconds) == minutes


SAMPLE_SIZES = [
    pytest.param(1, 1, id="one-unit-gives-1"),
    pytest.param(2, 1, id="two-units-give-1"),
    pytest.param(10, 1, id="ten-units-exactly-10-percent-give-1"),
    pytest.param(11, 2, id="eleven-units-round-up-to-2"),
    pytest.param(20, 2, id="twenty-units-exactly-10-percent-give-2"),
    pytest.param(21, 3, id="twenty-one-units-round-up-to-3"),
    pytest.param(30, 3, id="thirty-units-give-3"),
    pytest.param(31, 4, id="thirty-one-units-round-up-to-4"),
    pytest.param(45, 5, id="45-operations-gives-5"),
    pytest.param(60, 6, id="sixty-units-give-6"),
    pytest.param(100, 10, id="one-hundred-units-give-10"),
    pytest.param(101, 11, id="one-hundred-and-one-units-round-up-to-11"),
]


@pytest.mark.parametrize(("count", "size"), SAMPLE_SIZES)
def test_sample_of_a_document_is_10_percent_of_its_units_rounded_up(count, size):
    assert len(draw_sample(OPERATIONS[:count])) == size


@pytest.mark.parametrize(("count", "size"), SAMPLE_SIZES)
def test_sample_draws_distinct_units_of_the_document(count, size):
    units = OPERATIONS[:count]
    sample = draw_sample(units)
    assert (len(set(sample)), set(sample) <= set(units)) == (size, True)


def test_sample_of_a_one_unit_document_is_that_unit():
    assert draw_sample(["op-000"]) == ["op-000"]


def test_sample_draw_is_repeatable():
    assert draw_sample(ONE_HUNDRED) == draw_sample(list(ONE_HUNDRED))


def test_sample_seed_is_the_card_seed():
    assert SEED == 20261109


def test_estimate_of_the_tables_step_times_5_of_a_documents_45_operations(forty_five_and_one):
    _, names = forty_five_and_one
    assert len(names & set(FORTY_FIVE)) == 5


def test_ceiling_record_holds_5_of_a_documents_45_operations_as_its_sample(forty_five_and_one):
    record, _ = forty_five_and_one
    sample = list(record.sample["tables"]["forty-five.json"])
    assert (len(sample), len(set(sample)), set(sample) <= set(FORTY_FIVE)) == (5, 5, True)


def test_estimate_times_the_only_unit_of_a_one_unit_document(forty_five_and_one):
    _, names = forty_five_and_one
    assert ONLY_OPERATION in names


def test_ceiling_record_samples_the_only_unit_of_a_one_unit_document(forty_five_and_one):
    record, _ = forty_five_and_one
    assert list(record.sample["tables"]["one.json"]) == [ONLY_OPERATION]


def test_estimate_draws_the_same_sample_for_the_same_corpus_twice():
    first, _ = estimate_45_and_1()
    second, _ = estimate_45_and_1()
    assert {document: sorted(units) for document, units in first.sample["tables"].items()} == {
        document: sorted(units) for document, units in second.sample["tables"].items()
    }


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
    } == {"tables": {"a.json": 1, "b.json": 6}, "references": {"c.json": 1}}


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


def test_estimate_counts_a_documents_index_build_once_beside_its_extrapolated_queries(index_and_queries_record):
    assert index_and_queries_record.estimate_seconds == pytest.approx(100.0)


def test_ceiling_of_an_index_build_and_its_queries_is_120_percent_rounded_up(index_and_queries_record):
    assert index_and_queries_record.ceiling_minutes == 2


def test_estimate_samples_the_one_index_build_and_10_percent_of_the_queries(index_and_queries_record):
    assert {
        step: {document: len(units) for document, units in documents.items()}
        for step, documents in index_and_queries_record.sample.items()
    } == {"list-index": {"g.json": 1}, "list-cost": {"g.json": 2}}
