"""Stage 2a reads its ceiling from the estimator's record (.spec/p2-assembly-card.md, Addendum 4, requirement 56).

Stage 2a's ceiling is the one its record holds: the fixed 60 minutes is gone. The stage refuses to start without a
record, or with one whose timed steps are not every step it will run, and names what is missing. Stage 2a runs four
steps: "tables", "field-reachability", the list index build and list cost (Behaviour 10; the last two steps' names
are the ceiling module's LIST_INDEX_STEP and LIST_COST_STEP, which the spec does not name). So a record that did not
time field reachability is refused, as the spec's Given states, and so is one that did not time the list index build
or list cost. The estimator's units are W-BIG operations and W-GURU gold operations for the tables, gold field
pointers, by field query id, for field reachability, each document with decision queries for the list index build,
and queries for list cost, timed on a seeded sample. The small document holds no decision query, so the list index
build has no unit there.

The corpus is the hand pets corpus (pets_corpus, tests/p2_assembly/conftest.py), whose W-GURU document guru-pets.json
holds one gold operation, GET /pets. Every run and estimate is restricted to that document and counts under
FixedModelCounter, embedding with the hash embedder into a temporary cache (hand_stage_2a), so no tokenizer and no
model is loaded and no network or cache is read.

The record that runs out holds a ceiling of 0 minutes, so the stage outlasts it at its first progress report whatever
the wall clock reads; a stage that ignored the record would finish the document with status complete.
"""

import re

import pytest

from p2_assembly.ceiling import LIST_COST_STEP, LIST_INDEX_STEP, CeilingError, CeilingRecord, write_record
from p2_assembly.stage_2a import estimate_stage_2a, run_stage_2a
from p2_assembly.stage_limits import STAGE_2A_MAXIMUM_MINUTES

SMALL_W_GURU = "guru-pets.json"
COMMIT = "6303862f4b1e0c2d9a7b5e3f1c8d6a4b2e0f9c7d"


def record_of(steps, minutes):
    """A record that timed the steps given and holds a ceiling of `minutes`."""
    return CeilingRecord(
        estimate_seconds=0.0,
        ceiling_minutes=minutes,
        steps=steps,
        sample={step: {SMALL_W_GURU: ["GET /resources"]} for step in steps},
        commit=COMMIT,
        maximum_minutes=STAGE_2A_MAXIMUM_MINUTES,
        step_seconds=dict.fromkeys(steps, 0.0),
    )


@pytest.fixture(scope="module")
def run_small_document(hand_stage_2a, pets_corpus):
    """Stage 2a over the small W-GURU document, its ceiling read from the record at the path given and no limits given."""

    def run_small_document(ceiling):
        reported = []
        with hand_stage_2a.patched():
            return run_stage_2a(documents=[SMALL_W_GURU], report=reported.append, root=pets_corpus, ceiling=ceiling)

    return run_small_document


@pytest.fixture(scope="module")
def small_estimate(hand_stage_2a, pets_corpus):
    """The estimator's record for the small W-GURU document."""
    reported = []
    with hand_stage_2a.patched():
        return estimate_stage_2a(documents=[SMALL_W_GURU], report=reported.append, root=pets_corpus)


def test_stage_2a_refuses_to_run_without_a_ceiling_record(run_small_document):
    with pytest.raises(CeilingError):
        run_small_document(None)


def test_stage_2a_refuses_a_ceiling_path_that_holds_no_record(run_small_document, tmp_path):
    # Requirement 56: the refusal names what is missing, here the record at that path.
    with pytest.raises(CeilingError, match="no-such-record"):
        run_small_document(tmp_path / "no-such-record.json")


def test_stage_2a_refuses_a_ceiling_record_that_did_not_time_the_tables_step(run_small_document, tmp_path):
    path = tmp_path / "ceiling.json"
    write_record(record_of((), 60), path)
    with pytest.raises(CeilingError, match="tables"):
        run_small_document(path)


def test_stage_2a_refuses_a_ceiling_record_that_did_not_time_field_reachability(run_small_document, tmp_path):
    # Requirement 56's Given: a record that did not time field reachability is refused, naming what is missing.
    path = tmp_path / "ceiling.json"
    write_record(record_of(("tables",), 60), path)
    with pytest.raises(CeilingError, match="field-reachability"):
        run_small_document(path)


def test_stage_2a_refuses_a_ceiling_record_that_did_not_time_list_cost(run_small_document, tmp_path):
    # Requirement 56: a record whose timed steps are not every step stage 2a runs is refused, naming what is missing;
    # list cost is one of the steps stage 2a runs (Behaviour 10).
    path = tmp_path / "ceiling.json"
    write_record(record_of(("tables", "field-reachability", LIST_INDEX_STEP), 60), path)
    with pytest.raises(CeilingError, match=re.escape(LIST_COST_STEP)):
        run_small_document(path)


def test_stage_2a_refuses_a_ceiling_record_that_did_not_time_the_list_index_build(run_small_document, tmp_path):
    # Requirement 56: the list index build is one of the steps stage 2a runs, so a record without it is refused.
    path = tmp_path / "ceiling.json"
    write_record(record_of(("tables", "field-reachability", LIST_COST_STEP), 60), path)
    with pytest.raises(CeilingError, match=re.escape(LIST_INDEX_STEP)):
        run_small_document(path)


def test_stage_2a_stops_when_the_ceiling_the_record_holds_runs_out(run_small_document, tmp_path):
    path = tmp_path / "ceiling.json"
    write_record(record_of(("tables", "field-reachability", LIST_INDEX_STEP, LIST_COST_STEP), 0), path)
    assert run_small_document(path).status == "budget"


def test_estimate_of_stage_2a_times_every_step_stage_2a_runs(small_estimate):
    assert sorted(small_estimate.steps) == sorted(["field-reachability", "tables", LIST_INDEX_STEP, LIST_COST_STEP])


def test_estimate_of_stage_2a_records_a_sample_for_each_step(small_estimate):
    assert sorted(small_estimate.sample) == sorted(["field-reachability", "tables", LIST_INDEX_STEP, LIST_COST_STEP])


def test_estimate_of_the_list_index_build_has_no_unit_for_a_document_without_decision_queries(small_estimate):
    assert sum(len(units) for units in small_estimate.sample[LIST_INDEX_STEP].values()) == 0


def test_estimate_of_stage_2a_samples_the_gold_operation_of_a_w_guru_document(small_estimate):
    assert [len(units) for units in small_estimate.sample["tables"].values()] == [1]
