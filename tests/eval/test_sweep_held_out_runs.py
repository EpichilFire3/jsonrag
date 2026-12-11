"""The sweep's runs over the question records (jsonrag_eval.sweep_run): tuning, the held-out sweep, its rerun against a
later product version, and which questions each run reads.

Spec items (final-comparison): the ticket's criteria that no choice is changed by held-out results and that a rerun on
the held-out set against a later product version produces a second set of held-out figures beside the first; Behaviour
31 (the sweep can be rerun on the held-out set against a later product version); Data flow, Retrieval sweep 6 and 7
(the held-out questions run after the choice; the embedder check is open data only); the technical constraint that the
held-out set is read only by the final runs; Addendum 1 Behaviour 1 (each command does what its items say on fixture
documents with a stub embedder and no network request).

The records are built by hand over the fixture documents of sweep_fixtures. Every output directory is inside the test's
temporary directory, never under results/, and every test runs behind the shared network guard.
"""

import pytest
from sweep_fixtures import FIELD_GOLD, FIRST_PIPELINE, PATIENT, PATIENT_GOLD, build_sweeper, question

from jsonrag_eval.question_sets import QuestionRecords
from jsonrag_eval.sweep_choice import Choice, Choices, Setting
from jsonrag_eval.sweep_run import held_out, questions_of, tune

TUNING = question("q-tune")
HELD_OUT = question("q-held", kind="deep_fact", gold=FIELD_GOLD, split="held_out")
RESTRICTED_HELD_OUT = question(
    "q-patient", fmt="fhir", kind="deep_fact", document=PATIENT, gold=PATIENT_GOLD, split="held_out"
)
RECORDS = QuestionRecords(seed=7, questions=(TUNING, HELD_OUT), dropped=())
MIXED_RECORDS = QuestionRecords(seed=7, questions=(TUNING, HELD_OUT, RESTRICTED_HELD_OUT), dropped=())
CHOICES = Choices(
    choices=(
        Choice(
            format="openapi-small",
            setting=Setting(pipeline=FIRST_PIPELINE, k=10),
            basis="tuned",
            every_field=1.0,
            wins=None,
        ),
    )
)


@pytest.fixture
def sweeper(tmp_path, hash_embedder, no_hosted_endpoint):
    return build_sweeper(tmp_path, hash_embedder)


@pytest.fixture
def output(tmp_path):
    """An empty output directory inside the test's temporary directory."""
    directory = tmp_path / "sweep-output"
    directory.mkdir()
    return directory


def files_under(directory):
    """Every file under directory, by its path relative to it, with its bytes."""
    return {path.relative_to(directory): path.read_bytes() for path in directory.rglob("*") if path.is_file()}


def test_held_out_run_leaves_every_file_of_the_tuning_unchanged(sweeper, output):
    choices = tune(sweeper, RECORDS, output)
    tuning_files = files_under(output)
    assert sorted(tuning_files) != []
    held_out(sweeper, RECORDS, choices, output, "product-v1")
    outside_the_label = {path: data for path, data in files_under(output).items() if path.parts[0] != "product-v1"}
    assert outside_the_label == tuning_files


def test_rerun_under_a_later_label_is_written_beside_the_first(sweeper, output):
    held_out(sweeper, RECORDS, CHOICES, output, "product-v1")
    assert sorted(path.name for path in output.iterdir()) == ["product-v1"]
    held_out(sweeper, RECORDS, CHOICES, output, "product-v2")
    assert sorted(path.name for path in output.iterdir()) == ["product-v1", "product-v2"]


def test_rerun_under_a_later_label_leaves_the_first_set_unchanged(sweeper, output):
    held_out(sweeper, RECORDS, CHOICES, output, "product-v1")
    first = files_under(output / "product-v1")
    assert sorted(first) != []
    held_out(sweeper, RECORDS, CHOICES, output, "product-v2")
    assert files_under(output / "product-v1") == first


def test_held_out_run_returns_a_path_under_its_label(sweeper, output):
    written = held_out(sweeper, RECORDS, CHOICES, output, "product-v1")
    assert written.is_relative_to(output / "product-v1") is True


def test_held_out_questions_of_open_data_leave_out_restricted_formats():
    assert [found.id for found in questions_of(MIXED_RECORDS, "held_out", only_open=True)] == ["q-held"]


def test_tuning_questions_hold_no_held_out_question():
    assert [found.id for found in questions_of(MIXED_RECORDS, "tuning")] == ["q-tune"]
