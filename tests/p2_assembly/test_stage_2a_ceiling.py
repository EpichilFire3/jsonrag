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

The corpus is read-only data, read for real through the shared corpus_root fixture. Every run and estimate is
restricted to one small W-GURU document, sheetlabs.com__vedic-society__1.2__swagger.yaml, which holds one gold
operation; W-BIG's documents are too large to estimate or run whole in a test. The estimate and the zero-ceiling run
count tokens under the real model tokenizers, so they need the network or a populated Hugging Face cache.

The record that runs out holds a ceiling of 0 minutes, so the stage outlasts it at its first progress report whatever
the wall clock reads; a stage that ignored the record would finish the document with status complete.
"""

import re

import pytest

from p2_assembly.ceiling import LIST_COST_STEP, LIST_INDEX_STEP, CeilingError, CeilingRecord, write_record
from p2_assembly.stage_2a import estimate_stage_2a, run_stage_2a
from p2_assembly.stage_limits import STAGE_2A_MAXIMUM_MINUTES

SMALL_W_GURU = "sheetlabs.com__vedic-society__1.2__swagger.yaml"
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


def run_small_document(corpus_root, ceiling):
    """Stage 2a over the small W-GURU document, its ceiling read from the record at `ceiling` and no limits given."""
    reported = []
    return run_stage_2a(documents=[SMALL_W_GURU], report=reported.append, root=corpus_root, ceiling=ceiling)


@pytest.fixture(scope="module")
def small_estimate(corpus_root):
    """The estimator's record for the small W-GURU document."""
    reported = []
    return estimate_stage_2a(documents=[SMALL_W_GURU], report=reported.append, root=corpus_root)


def test_stage_2a_refuses_to_run_without_a_ceiling_record(corpus_root):
    with pytest.raises(CeilingError):
        run_small_document(corpus_root, None)


def test_stage_2a_refuses_a_ceiling_path_that_holds_no_record(corpus_root, tmp_path):
    # Requirement 56: the refusal names what is missing, here the record at that path.
    with pytest.raises(CeilingError, match="no-such-record"):
        run_small_document(corpus_root, tmp_path / "no-such-record.json")


def test_stage_2a_refuses_a_ceiling_record_that_did_not_time_the_tables_step(corpus_root, tmp_path):
    path = tmp_path / "ceiling.json"
    write_record(record_of((), 60), path)
    with pytest.raises(CeilingError, match="tables"):
        run_small_document(corpus_root, path)


def test_stage_2a_refuses_a_ceiling_record_that_did_not_time_field_reachability(corpus_root, tmp_path):
    # Requirement 56's Given: a record that did not time field reachability is refused, naming what is missing.
    path = tmp_path / "ceiling.json"
    write_record(record_of(("tables",), 60), path)
    with pytest.raises(CeilingError, match="field-reachability"):
        run_small_document(corpus_root, path)


def test_stage_2a_refuses_a_ceiling_record_that_did_not_time_list_cost(corpus_root, tmp_path):
    # Requirement 56: a record whose timed steps are not every step stage 2a runs is refused, naming what is missing;
    # list cost is one of the steps stage 2a runs (Behaviour 10).
    path = tmp_path / "ceiling.json"
    write_record(record_of(("tables", "field-reachability", LIST_INDEX_STEP), 60), path)
    with pytest.raises(CeilingError, match=re.escape(LIST_COST_STEP)):
        run_small_document(corpus_root, path)


def test_stage_2a_refuses_a_ceiling_record_that_did_not_time_the_list_index_build(corpus_root, tmp_path):
    # Requirement 56: the list index build is one of the steps stage 2a runs, so a record without it is refused.
    path = tmp_path / "ceiling.json"
    write_record(record_of(("tables", "field-reachability", LIST_COST_STEP), 60), path)
    with pytest.raises(CeilingError, match=re.escape(LIST_INDEX_STEP)):
        run_small_document(corpus_root, path)


def test_stage_2a_stops_when_the_ceiling_the_record_holds_runs_out(corpus_root, tmp_path):
    path = tmp_path / "ceiling.json"
    write_record(record_of(("tables", "field-reachability", LIST_INDEX_STEP, LIST_COST_STEP), 0), path)
    assert run_small_document(corpus_root, path).status == "budget"


def test_estimate_of_stage_2a_times_every_step_stage_2a_runs(small_estimate):
    assert sorted(small_estimate.steps) == sorted(["field-reachability", "tables", LIST_INDEX_STEP, LIST_COST_STEP])


def test_estimate_of_stage_2a_records_a_sample_for_each_step(small_estimate):
    assert sorted(small_estimate.sample) == sorted(["field-reachability", "tables", LIST_INDEX_STEP, LIST_COST_STEP])


def test_estimate_of_the_list_index_build_has_no_unit_for_a_document_without_decision_queries(small_estimate):
    assert sum(len(units) for units in small_estimate.sample[LIST_INDEX_STEP].values()) == 0


def test_estimate_of_stage_2a_samples_the_gold_operation_of_a_w_guru_document(small_estimate):
    assert [len(units) for units in small_estimate.sample["tables"].values()] == [1]
