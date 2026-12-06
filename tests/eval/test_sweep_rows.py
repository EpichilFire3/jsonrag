"""The retrieval sweep's rows (jsonrag_eval.sweep): every rung, chunker, chunk size, ranking, budget and top-k has a score
for every question that has retrieval gold, and the table drawn from them.

Spec items (final-comparison): Behaviour 1 (three rungs, each with a result for every question), 2 (four chunkers, three
rankings, chunk sizes 256 and 512), 22 (budgets 2,000, 4,000 and 8,000 tokens; top-k 5, 10 and 20), Addendum 1
Clarification 3 (only questions with retrieval gold; a failed derive is recorded on the jsonrag rungs in place of a
result) and Clarification 4 (full jsonrag runs under each of its three rankings at each budget, top-k not applying to
it), and the ticket's demo (the table with the chosen standard pipeline).

The grid is counted by hand: the standard pipeline is 4 chunkers x 2 sizes x 3 rankings x 3 budgets x 3 top-k = 216 rows,
the recipe pipeline 3 rankings x 3 budgets x 3 top-k = 27, full jsonrag 3 rankings x 3 budgets = 9; 252 in all.

A row's rung is told by its shape, since the bundle does not name the rung values: a standard pipeline row has a chunker,
a recipe pipeline row has no chunker and a k, a full jsonrag row has neither. Every test runs on fixture documents with
the hash embedder, behind the shared network guard, so a sweep that opened a connection would fail it.
"""

import pytest
from sweep_fixtures import (
    FIELD_GOLD,
    FIRST_PIPELINE,
    HARBOUR,
    HARBOUR_GOLD,
    PATIENT,
    build_sweeper,
    question,
)

from jsonrag_eval.question_gold import AbsenceGold, BenchmarkGold
from jsonrag_eval.sweep import FULL_SELECTION, sweep
from jsonrag_eval.sweep_choice import Choice, Choices, Setting, tabulate
from jsonrag_eval.sweep_rungs import RungUnavailable

DERIVE_FAILURE = "derive found no primary unit in the GeoJSON metaschema"


def rung_shape(row):
    """standard, recipe or jsonrag, by the row's shape (see the module docstring)."""
    if row.chunker is not None:
        return "standard"
    if row.k is not None:
        return "recipe"
    return "jsonrag"


def refuse_to_derive(name, document):
    """A class_for whose derive failed for the scope, as Classes reports an unseen format it cannot build."""
    raise RungUnavailable(DERIVE_FAILURE)


@pytest.fixture
def sweeper(tmp_path, hash_embedder, no_hosted_endpoint):
    """A sweeper over the fixture documents, with the hash embedder, behind the network guard."""
    return build_sweeper(tmp_path, hash_embedder)


@pytest.fixture
def failing_sweeper(tmp_path, hash_embedder, no_hosted_endpoint):
    """A sweeper whose retriever class cannot be built for any scope."""
    return build_sweeper(tmp_path, hash_embedder, class_for=refuse_to_derive)


def test_standard_pipeline_scores_every_chunker_size_ranking_budget_and_top_k_once(sweeper):
    rows = list(sweeper.rows(question("q-unit"), FULL_SELECTION))
    settings = [
        (row.chunker, row.size, row.ranking, row.budget, row.k) for row in rows if rung_shape(row) == "standard"
    ]
    assert (len(settings), len(set(settings))) == (216, 216)


def test_standard_pipeline_uses_four_chunkers_and_three_rankings(sweeper):
    rows = list(sweeper.rows(question("q-unit"), FULL_SELECTION))
    standard = [row for row in rows if rung_shape(row) == "standard"]
    assert (len({row.chunker for row in standard}), len({row.ranking for row in standard})) == (4, 3)


def test_standard_pipeline_cuts_at_chunk_sizes_256_and_512(sweeper):
    rows = list(sweeper.rows(question("q-unit"), FULL_SELECTION))
    assert {row.size for row in rows if rung_shape(row) == "standard"} == {256, 512}


def test_every_rung_assembles_at_budgets_2000_4000_and_8000(sweeper):
    rows = list(sweeper.rows(question("q-unit"), FULL_SELECTION))
    assert {(rung_shape(row), row.budget) for row in rows} == {
        ("standard", 2000),
        ("standard", 4000),
        ("standard", 8000),
        ("recipe", 2000),
        ("recipe", 4000),
        ("recipe", 8000),
        ("jsonrag", 2000),
        ("jsonrag", 4000),
        ("jsonrag", 8000),
    }


def test_standard_pipeline_assembles_at_top_k_5_10_and_20(sweeper):
    rows = list(sweeper.rows(question("q-unit"), FULL_SELECTION))
    assert {row.k for row in rows if rung_shape(row) == "standard"} == {5, 10, 20}


def test_recipe_pipeline_scores_each_ranking_budget_and_top_k_once_without_a_chunker(sweeper):
    rows = list(sweeper.rows(question("q-unit"), FULL_SELECTION))
    recipe = [(row.size, row.ranking, row.budget, row.k) for row in rows if rung_shape(row) == "recipe"]
    assert (len(recipe), len(set(recipe)), {(size, k) for size, _, _, k in recipe}) == (
        27,
        27,
        {(None, 5), (None, 10), (None, 20)},
    )


def test_full_jsonrag_has_no_top_k_and_one_row_per_ranking_and_budget(sweeper):
    rows = list(sweeper.rows(question("q-unit"), FULL_SELECTION))
    jsonrag = [(row.size, row.ranking, row.budget) for row in rows if rung_shape(row) == "jsonrag"]
    assert (len(jsonrag), len(set(jsonrag)), {size for size, _, _ in jsonrag}) == (9, 9, {None})


def test_sweep_records_three_rungs(sweeper):
    rows = list(sweeper.rows(question("q-unit"), FULL_SELECTION))
    assert len({row.rung for row in rows}) == 3


def test_every_row_of_a_buildable_scope_carries_a_score(sweeper):
    rows = list(sweeper.rows(question("q-unit"), FULL_SELECTION))
    unscored = [(rung_shape(row), row.ranking, row.budget, row.k) for row in rows if row.every_field is None]
    assert (len(rows), unscored) == (252, [])


def test_question_with_field_gold_gets_a_row_for_every_setting_of_every_rung(sweeper):
    rows = list(sweeper.rows(question("q-field", kind="deep_fact", gold=FIELD_GOLD), FULL_SELECTION))
    assert sorted(rung_shape(row) for row in rows) == ["jsonrag"] * 9 + ["recipe"] * 27 + ["standard"] * 216


@pytest.mark.parametrize(
    "no_retrieval_question",
    [
        pytest.param(
            question("q-absent", kind="absent_null", gold=AbsenceGold(key="deprecated", state="absent")),
            id="absent-key",
        ),
        pytest.param(
            question("q-null", kind="absent_null", gold=AbsenceGold(key="summary", state="null")),
            id="null-key",
        ),
        pytest.param(
            question(
                "q-benchmark", fmt="fhir", kind="deep_fact", document=PATIENT, gold=BenchmarkGold(answer="72 bpm")
            ),
            id="fhir-benchmark-answer-without-a-field-pointer",
        ),
    ],
)
def test_question_without_retrieval_gold_gets_no_rows(sweeper, no_retrieval_question):
    assert list(sweeper.rows(no_retrieval_question, FULL_SELECTION)) == []


def test_sweep_gives_rows_for_each_question_with_retrieval_gold(sweeper):
    questions = [
        question("q-unit"),
        question("q-field", kind="deep_fact", gold=FIELD_GOLD),
        question("q-absent", kind="absent_null", gold=AbsenceGold(key="deprecated", state="absent")),
    ]
    rows = list(sweep(sweeper, questions, FULL_SELECTION))
    assert sorted((row.question, rung_shape(row)) for row in rows) == sorted(
        [("q-field", "jsonrag")] * 9
        + [("q-field", "recipe")] * 27
        + [("q-field", "standard")] * 216
        + [("q-unit", "jsonrag")] * 9
        + [("q-unit", "recipe")] * 27
        + [("q-unit", "standard")] * 216
    )


def harbour_question():
    return question("q-harbour", fmt="geojson", document=HARBOUR, gold=HARBOUR_GOLD, split="held_out")


def test_unseen_format_whose_derive_failed_records_the_failure_on_the_recipe_and_jsonrag_rungs(failing_sweeper):
    rows = list(failing_sweeper.rows(harbour_question(), FULL_SELECTION))
    failed = {(row.every_field, row.fraction, DERIVE_FAILURE in str(row.note)) for row in rows if row.chunker is None}
    assert failed == {(None, None, True)}


def test_unseen_format_whose_derive_failed_records_both_the_recipe_and_jsonrag_rungs(failing_sweeper):
    rows = list(failing_sweeper.rows(harbour_question(), FULL_SELECTION))
    standard_rungs = {row.rung for row in rows if row.chunker is not None}
    failed_rungs = {row.rung for row in rows if row.chunker is None}
    assert (len(failed_rungs), failed_rungs & standard_rungs) == (2, set())


def test_unseen_format_whose_derive_failed_still_scores_the_standard_pipeline(failing_sweeper):
    rows = list(failing_sweeper.rows(harbour_question(), FULL_SELECTION))
    standard = [row for row in rows if row.chunker is not None]
    assert (len(standard), [row for row in standard if row.every_field is None]) == (216, [])


CHOSEN = Choices(
    choices=(
        Choice(
            format="openapi-small",
            setting=Setting(pipeline=FIRST_PIPELINE, k=10),
            basis="tuned",
            every_field=None,
            wins=None,
        ),
    )
)


def two_questions():
    return [question("q-unit"), question("q-field", kind="deep_fact", gold=FIELD_GOLD)]


def test_table_marks_only_the_chosen_standard_pipeline_at_its_top_k(sweeper):
    rows = list(sweep(sweeper, two_questions(), FULL_SELECTION))
    cells = tabulate(rows, CHOSEN)
    chosen = {(cell.chunker, cell.size, cell.ranking, cell.k) for cell in cells if cell.is_chosen}
    assert chosen == {(FIRST_PIPELINE.chunker, FIRST_PIPELINE.size, FIRST_PIPELINE.ranking, 10)}


def test_table_has_a_cell_for_every_setting_over_both_questions(sweeper):
    rows = list(sweep(sweeper, two_questions(), FULL_SELECTION))
    cells = tabulate(rows, CHOSEN)
    assert (len(cells), {(cell.format, cell.questions) for cell in cells}) == (252, {("openapi-small", 2)})


def test_table_has_no_cell_for_a_rung_that_could_not_be_built(failing_sweeper):
    rows = list(failing_sweeper.rows(harbour_question(), FULL_SELECTION))
    cells = tabulate(rows, Choices(choices=()))
    assert (len(cells), [cell for cell in cells if cell.chunker is None]) == (216, [])
