"""The embedder check command (jsonrag_eval.sweep_run.embedder_check) and the chosen-setting mark of the comparison
(jsonrag_eval.sweep_embedding.compare with choices).

Spec items (final-comparison): the ticket's criterion 5 (text-embedding-3-large figures beside the bge-base figures for
each chosen standard pipeline and the recipe pipeline); Behaviour 23 (the open-data formats embedded with
text-embedding-3-large, for each format's best standard pipeline and for the recipe pipeline, reported beside the
bge-base figures); Data flow, Retrieval sweep 7 (open data only); Addendum 1 Behaviour 1 (fixture documents, a stub
client, no paid call and no network request).

The hash embedder of tests/conftest.py stands in for text-embedding-3-large; the bge-base rows are the held-out run's
own output under the same label. Every directory is inside the test's temporary directory, and every test runs behind
the shared network guard. The layout of the check's output beyond its rows is not stated, so rows are found by reading
each file under the returned directory through read_rows, and the beside figures are not read from disk.
"""

import pytest
from sweep_fixtures import (
    FIRST_PIPELINE,
    NARROW,
    PATIENT,
    PATIENT_GOLD,
    SECOND_PIPELINE,
    build_sweeper,
    key,
    question,
    read_rung,
    scored_row,
)

from jsonrag_eval.question_sets import QuestionRecords
from jsonrag_eval.sweep_choice import Choice, Choices, Setting
from jsonrag_eval.sweep_embedding import compare
from jsonrag_eval.sweep_run import embedder_check, held_out, read_rows, write_rows

LABEL = "product-v1"
OPEN_A = question("q-open-a", split="held_out")
OPEN_B = question("q-open-b", fmt="crd", split="held_out")
RESTRICTED = question("q-patient", fmt="fhir", kind="deep_fact", document=PATIENT, gold=PATIENT_GOLD, split="held_out")
RECORDS = QuestionRecords(seed=7, questions=(OPEN_A, OPEN_B, RESTRICTED), dropped=())


def choice(fmt, pipeline, k):
    return Choice(format=fmt, setting=Setting(pipeline=pipeline, k=k), basis="tuned", every_field=0.5, wins=None)


CHOICES = Choices(choices=(choice("openapi-small", FIRST_PIPELINE, 10), choice("crd", SECOND_PIPELINE, 5)))
OWN_PIPELINE = {"q-open-a": key(FIRST_PIPELINE), "q-open-b": key(SECOND_PIPELINE)}


def rows_under(directory):
    """Every row a file under directory holds, read through read_rows; a file that holds no rows adds none."""
    found = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        try:
            found.extend(read_rows(path))
        except ValueError:
            continue
    return found


@pytest.fixture
def checked(tmp_path, hash_embedder, no_hosted_endpoint):
    """The check's rows, after a held-out run under LABEL gave the bge-base rows it is laid beside."""
    sweeper = build_sweeper(tmp_path, hash_embedder)
    held = held_out(sweeper, RECORDS, CHOICES, tmp_path / "held-out", LABEL)
    bge = tmp_path / "bge-rows.jsonl"
    assert write_rows(bge, rows_under(held)) > 0
    written = embedder_check(sweeper, RECORDS, CHOICES, tmp_path / "check", LABEL, bge)
    return rows_under(written)


def test_embedder_check_returns_a_directory_holding_its_rows(checked):
    assert sorted({row.question for row in checked}) == ["q-open-a", "q-open-b"]


def test_embedder_check_gives_no_row_to_a_restricted_question(checked):
    assert RESTRICTED in RECORDS.questions
    assert [row for row in checked if row.question == "q-patient"] == []


def test_embedder_check_runs_each_question_only_under_its_own_formats_chosen_standard_pipeline(checked):
    pipelines = {(row.question, (row.chunker, row.size, row.ranking)) for row in checked if row.chunker is not None}
    assert pipelines == set(OWN_PIPELINE.items())


def test_embedder_check_runs_the_recipe_pipeline_for_each_open_question(checked):
    with_recipe = {row.question for row in checked if row.chunker is None and row.k is not None}
    assert with_recipe == {"q-open-a", "q-open-b"}


def test_embedder_check_runs_no_full_jsonrag_row(checked):
    assert [row for row in checked if row.chunker is None and row.k is None] == []


@pytest.fixture(scope="module")
def standard(tmp_path_factory, make_hash_embedder, refuse_connections):
    """The rung value of a standard pipeline row, from a narrow sweep behind the network guard."""
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        return read_rung(tmp_path_factory.mktemp("rung"), make_hash_embedder(), NARROW)


def test_comparison_with_choices_marks_only_the_formats_own_pipeline_at_its_chosen_k(standard):
    rows = [
        scored_row(standard, "crd-q0", "crd", SECOND_PIPELINE, True, fraction=1.0, k=5, split="held_out"),
        scored_row(standard, "crd-q0", "crd", SECOND_PIPELINE, True, fraction=1.0, k=10, split="held_out"),
        scored_row(standard, "crd-q0", "crd", FIRST_PIPELINE, True, fraction=1.0, k=5, split="held_out"),
    ]
    marks = {
        ((entry.chunker, entry.size, entry.ranking), entry.k): entry.is_chosen
        for entry in compare(rows, rows, CHOICES)
    }
    assert marks == {
        (key(SECOND_PIPELINE), 5): True,
        (key(SECOND_PIPELINE), 10): False,
        (key(FIRST_PIPELINE), 5): False,
    }
