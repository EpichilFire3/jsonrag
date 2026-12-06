"""The figures of the final comparison's report (jsonrag_eval.report_tables) and its two hand-written SVGs
(jsonrag_eval.report_charts), computed from hand-written stored rows.

Spec items (final-comparison): Behaviour 27 (script-vs-judge agreement per format), 28 (the curated headline over the
cases where structure matters, either condition sufficing; "where we lose"; the scatter; the per-question token cost of
each document too large to paste), 29 (each README bar is the script grade averaged over the two answering models; a
format where full jsonrag does not beat both other arms is left off); Failure 32 and 33 (every right-answer rate is right
answers over all questions of its cell, "ran out of window" and "does not fit the window" their own segments; the
whole-document arm also rated over the questions that fit); Addendum 1 clarifications 10 (an unreadable judge verdict is
counted and listed), 12 (end-to-end losses per format, kind and model, ties included, judge grade beside) and 14
(retrieval losses: every cell of a group, kind, budget and ranking where any standard or recipe setting matched or beat
full jsonrag, the best rival setting named); Behaviour 28's full tables also break the retrieval sweep down by kind.

Every expected figure is a literal derived by hand from the rows each test builds (report_fixtures).
"""

import pytest
from report_fixtures import (
    CHARTED,
    MODEL_A,
    MODEL_B,
    NO_FIT,
    NOT_BUILT,
    RAN_OUT,
    TIED,
    UNREADABLE,
    R,
    W,
    cell,
    charted_and_tied_rows,
    slice_row,
    sweep_row,
)
from sweep_fixtures import FIRST_PIPELINE, question

from jsonrag_eval.question_gold import Place, UnitGold
from jsonrag_eval.question_sets import QuestionRecords
from jsonrag_eval.report_charts import bar_chart, scatter
from jsonrag_eval.report_tables import (
    Tally,
    agreements,
    disagreements,
    headline,
    is_structure_row,
    kind_cells,
    losses,
    oversize_questions,
    retrieval_losses,
    scatter_points,
    tally,
    token_costs,
)
from jsonrag_eval.slice_run import FORMATS

# The standard pipelines' rows carry their pipeline's ranking, so full jsonrag and the recipe pipeline are compared with
# them under that ranking; the other ranking is any one the first pipeline does not use.
RANKING = FIRST_PIPELINE.ranking
OTHER_RANKING = next(name for name in ("keyword", "embedding", "hybrid") if name != RANKING)


def test_tally_counts_each_outcome_as_its_own_segment():
    rows = [
        slice_row("q-0", "jsonrag-tools", MODEL_A, R),
        slice_row("q-1", "jsonrag-tools", MODEL_A, R),
        slice_row("q-2", "jsonrag-tools", MODEL_A, W),
        slice_row("q-3", "jsonrag-tools", MODEL_A, RAN_OUT),
        slice_row("q-4", "whole-document", MODEL_A, NO_FIT),
        slice_row("q-5", "jsonrag-tools", MODEL_A, NOT_BUILT),
    ]
    assert tally(rows) == Tally(right=2, wrong=1, ran_out=1, no_fit=1, not_built=1)


@pytest.mark.parametrize(
    ("arm", "outcomes", "rate"),
    [
        pytest.param("jsonrag-tools", [R, W, RAN_OUT, RAN_OUT], 0.25, id="ran-out-in-denominator"),
        pytest.param("whole-document", [R, NO_FIT], 0.5, id="no-fit-in-denominator"),
        pytest.param("jsonrag-tools", [R, NOT_BUILT, NOT_BUILT, NOT_BUILT], 0.25, id="not-built-in-denominator"),
        pytest.param("jq-agent", [R], 1.0, id="one-right"),
        pytest.param("jq-agent", [W, RAN_OUT], 0.0, id="none-right"),
    ],
)
def test_rate_keeps_window_outcomes_in_the_denominator(arm, outcomes, rate):
    assert tally(cell(arm, MODEL_A, outcomes, prefix="q")).rate == pytest.approx(rate)


def test_rate_over_fit_leaves_out_questions_whose_document_does_not_fit():
    rows = cell("whole-document", MODEL_A, [R, W, NO_FIT, NO_FIT], prefix="q")
    assert tally(rows).rate_over_fit == pytest.approx(0.5)


def test_rate_of_a_cell_with_no_questions_is_none():
    assert tally([]).rate is None


def test_oversize_questions_are_the_whole_document_arms_no_fit_questions():
    rows = [
        slice_row("q-big", "whole-document", MODEL_A, NO_FIT),
        slice_row("q-big", "whole-document", MODEL_B, NO_FIT),
        slice_row("q-small", "whole-document", MODEL_A, R),
        slice_row("q-long", "jsonrag-tools", MODEL_A, RAN_OUT),
    ]
    assert oversize_questions(rows) == {"q-big"}


@pytest.mark.parametrize(
    ("kind", "oversize", "is_structure"),
    [
        pytest.param("deep_fact", set(), True, id="deep-fact"),
        pytest.param("count_list", set(), True, id="count-list"),
        pytest.param("absent_null", set(), True, id="absent-null"),
        pytest.param("find_unit", set(), False, id="find-unit-on-a-document-that-fits"),
        pytest.param("join", set(), False, id="join-on-a-document-that-fits"),
        pytest.param("join", {"q-0"}, True, id="join-on-an-oversize-document"),
        pytest.param("find_unit", {"q-0"}, True, id="find-unit-on-an-oversize-document"),
    ],
)
def test_structure_row_is_a_structure_kind_or_an_oversize_question(kind, oversize, is_structure):
    row = slice_row("q-0", "jsonrag-tools", MODEL_A, R, kind=kind)
    assert is_structure_row(row, oversize) is is_structure


def test_headline_charts_only_the_format_full_jsonrag_beat_on_structure_cases():
    assert {CHARTED, TIED} <= set(FORMATS)
    assert headline(charted_and_tied_rows()).formats == (CHARTED,)


def test_headline_leaves_off_a_format_where_full_jsonrag_only_ties():
    assert TIED in FORMATS
    left_off = headline(charted_and_tied_rows()).left_off
    assert [entry.format for entry in left_off] == [TIED]


def test_headline_bar_is_the_script_grade_averaged_over_both_models():
    bars = headline(charted_and_tied_rows()).bars
    rates = [bar.rate for bar in bars if (bar.format, bar.arm) == (CHARTED, "jsonrag-tools")]
    assert rates == [pytest.approx(0.75)]


def test_headline_counts_find_unit_questions_on_an_oversize_document():
    rows = [
        *cell("whole-document", MODEL_A, [NO_FIT, NO_FIT], prefix="ov", kind="find_unit", given_tokens=140_000),
        *cell("whole-document", MODEL_B, [NO_FIT, NO_FIT], prefix="ov", kind="find_unit", given_tokens=140_000),
        *cell("jsonrag-tools", MODEL_A, [R, R], prefix="ov", kind="find_unit"),
        *cell("jsonrag-tools", MODEL_B, [R, R], prefix="ov", kind="find_unit"),
        *cell("standard", MODEL_A, [W, W], prefix="ov", kind="find_unit"),
        *cell("standard", MODEL_B, [W, W], prefix="ov", kind="find_unit"),
        *cell("jq-agent", MODEL_A, [W, W], prefix="ov", kind="find_unit"),
        *cell("jq-agent", MODEL_B, [W, W], prefix="ov", kind="find_unit"),
    ]
    assert CHARTED in FORMATS
    assert headline(rows).formats == (CHARTED,)


def test_bar_chart_is_svg():
    assert "<svg" in bar_chart(headline(charted_and_tied_rows()))


def losing_rows():
    """openapi-small under model-a. Deep-fact questions q-0 to q-2: full jsonrag right 2 of 3 (judge right 1 of 3); the
    standard pipeline ties it at 2 of 3; the jq agent 1 of 3; the whole document right on the one question that fits;
    jsonrag context only right 3 of 3 (not a rival). Join questions j-0 and j-1: full jsonrag right on both, every rival
    on neither."""
    return [
        *cell("jsonrag-tools", MODEL_A, [R, R, W], prefix="q", judges=[R, W, W]),
        *cell("standard", MODEL_A, [R, R, W], prefix="q"),
        *cell("jq-agent", MODEL_A, [R, W, W], prefix="q"),
        *cell("whole-document", MODEL_A, [R, NO_FIT, NO_FIT], prefix="q"),
        *cell("jsonrag-context", MODEL_A, [R, R, R], prefix="q"),
        *cell("jsonrag-tools", MODEL_A, [R, R], prefix="j", kind="join"),
        *cell("standard", MODEL_A, [W, W], prefix="j", kind="join"),
        *cell("jq-agent", MODEL_A, [W, W], prefix="j", kind="join"),
        *cell("whole-document", MODEL_A, [W, W], prefix="j", kind="join"),
    ]


def test_losses_name_every_cell_a_rival_matched_or_beat():
    named = {(loss.format, loss.kind, loss.model, loss.rival) for loss in losses(losing_rows())}
    assert named == {
        (CHARTED, "deep_fact", MODEL_A, "standard"),
        (CHARTED, "deep_fact", MODEL_A, "whole-document"),
    }


def test_whole_document_loss_is_rated_over_questions_that_fit():
    found = [
        (loss.questions, loss.jsonrag, loss.rival_rate, loss.of)
        for loss in losses(losing_rows())
        if loss.rival == "whole-document"
    ]
    assert found == [(3, pytest.approx(2 / 3), pytest.approx(1.0), 1)]


def test_loss_carries_the_judge_grade_of_full_jsonrag():
    found = [loss.judge_jsonrag for loss in losses(losing_rows()) if loss.rival == "standard"]
    assert found == [pytest.approx(1 / 3)]


def retrieval_records():
    return QuestionRecords(
        seed=7,
        questions=(question("sw-0", split="held_out"), question("sw-1", split="held_out")),
        dropped=(),
    )


def sweep_cells():
    """Four cells of the openapi-small find-unit questions sw-0 and sw-1, each a budget and a ranking.

    8,000 tokens under RANKING: full jsonrag 1 of 2; the first pipeline at top-k 10 0 of 2 (worse), at top-k 5 2 of 2
    (beats, the best rival), the recipe pipeline at top-k 10 1 of 2 (a tie). 8,000 under OTHER_RANKING: full jsonrag 2
    of 2, the recipe pipeline 1 of 2 (worse, so the cell is not named). 4,000 under RANKING: full jsonrag 0 of 2, the
    recipe pipeline 1 of 2 (beats). 4,000 under OTHER_RANKING: full jsonrag 1 of 2, the recipe pipeline 1 of 2 (a tie).
    """
    return [
        sweep_row("sw-0", "jsonrag", RANKING, True),
        sweep_row("sw-1", "jsonrag", RANKING, False),
        sweep_row("sw-0", "standard", RANKING, False, pipeline=FIRST_PIPELINE, k=10),
        sweep_row("sw-1", "standard", RANKING, False, pipeline=FIRST_PIPELINE, k=10),
        sweep_row("sw-0", "standard", RANKING, True, pipeline=FIRST_PIPELINE, k=5),
        sweep_row("sw-1", "standard", RANKING, True, pipeline=FIRST_PIPELINE, k=5),
        sweep_row("sw-0", "recipe", RANKING, True, k=10),
        sweep_row("sw-1", "recipe", RANKING, False, k=10),
        sweep_row("sw-0", "jsonrag", OTHER_RANKING, True),
        sweep_row("sw-1", "jsonrag", OTHER_RANKING, True),
        sweep_row("sw-0", "recipe", OTHER_RANKING, True, k=10),
        sweep_row("sw-1", "recipe", OTHER_RANKING, False, k=10),
        sweep_row("sw-0", "jsonrag", RANKING, False, budget=4000),
        sweep_row("sw-1", "jsonrag", RANKING, False, budget=4000),
        sweep_row("sw-0", "recipe", RANKING, True, k=10, budget=4000),
        sweep_row("sw-1", "recipe", RANKING, False, k=10, budget=4000),
        sweep_row("sw-0", "jsonrag", OTHER_RANKING, True, budget=4000),
        sweep_row("sw-1", "jsonrag", OTHER_RANKING, False, budget=4000),
        sweep_row("sw-0", "recipe", OTHER_RANKING, False, k=10, budget=4000),
        sweep_row("sw-1", "recipe", OTHER_RANKING, True, k=10, budget=4000),
    ]


def test_retrieval_loss_names_every_cell_some_setting_matched_or_beat():
    found = {
        (loss.budget, loss.ranking, loss.kind, loss.rung, loss.questions, loss.jsonrag, loss.rival_rate)
        for loss in retrieval_losses(sweep_cells(), retrieval_records())
    }
    assert found == {
        (8000, RANKING, "find_unit", "standard", 2, 0.5, 1.0),
        (4000, RANKING, "find_unit", "recipe", 2, 0.0, 0.5),
        (4000, OTHER_RANKING, "find_unit", "recipe", 2, 0.5, 0.5),
    }


def test_retrieval_loss_states_the_best_rival_setting_of_its_cell():
    found = {
        (loss.budget, loss.ranking): (loss.rung, loss.chunker, loss.size, loss.k)
        for loss in retrieval_losses(sweep_cells(), retrieval_records())
    }
    assert found == {
        (8000, RANKING): ("standard", FIRST_PIPELINE.chunker, FIRST_PIPELINE.size, 5),
        (4000, RANKING): ("recipe", None, None, 10),
        (4000, OTHER_RANKING): ("recipe", None, None, 10),
    }


def test_retrieval_rung_that_could_not_be_built_counts_as_every_field_missing():
    rows = [
        sweep_row("sw-0", "jsonrag", RANKING, None, note="derive failed"),
        sweep_row("sw-1", "jsonrag", RANKING, None, note="derive failed"),
        sweep_row("sw-0", "standard", RANKING, False, pipeline=FIRST_PIPELINE, k=10),
        sweep_row("sw-1", "standard", RANKING, False, pipeline=FIRST_PIPELINE, k=10),
    ]
    found = [(loss.rung, loss.jsonrag, loss.rival_rate) for loss in retrieval_losses(rows, retrieval_records())]
    assert found == [("standard", pytest.approx(0.0), pytest.approx(0.0))]


def test_kind_cells_give_the_means_of_each_format_kind_and_setting():
    """The first pipeline at top-k 10: find-unit sw-0 every field (fraction 1.0) and sw-1 not (0.5), means 0.5 and
    0.75; deep-fact sd-0 and sd-1 every field, means 1.0 and 1.0 (pooled over both kinds the means would be 0.75 and
    0.875). At top-k 5: find-unit sw-0 alone, not every field (0.0)."""
    chunker, size = FIRST_PIPELINE.chunker, FIRST_PIPELINE.size
    rows = [
        sweep_row("sw-0", "standard", RANKING, True, pipeline=FIRST_PIPELINE, k=10, fraction=1.0),
        sweep_row("sw-1", "standard", RANKING, False, pipeline=FIRST_PIPELINE, k=10, fraction=0.5),
        sweep_row("sd-0", "standard", RANKING, True, pipeline=FIRST_PIPELINE, k=10, kind="deep_fact"),
        sweep_row("sd-1", "standard", RANKING, True, pipeline=FIRST_PIPELINE, k=10, kind="deep_fact"),
        sweep_row("sw-0", "standard", RANKING, False, pipeline=FIRST_PIPELINE, k=5, fraction=0.0),
    ]
    found = {
        (
            entry.format,
            entry.kind,
            entry.rung,
            entry.chunker,
            entry.size,
            entry.ranking,
            entry.budget,
            entry.k,
            entry.questions,
            entry.every_field,
            entry.fraction,
        )
        for entry in kind_cells(rows)
    }
    assert found == {
        (CHARTED, "find_unit", "standard", chunker, size, RANKING, 8000, 10, 2, 0.5, 0.75),
        (CHARTED, "deep_fact", "standard", chunker, size, RANKING, 8000, 10, 2, 1.0, 1.0),
        (CHARTED, "find_unit", "standard", chunker, size, RANKING, 8000, 5, 1, 0.0, 0.0),
    }


def test_kind_cell_counts_a_row_that_could_not_be_built_as_every_field_missing():
    rows = [
        sweep_row("sw-0", "jsonrag", RANKING, None, note="derive failed"),
        sweep_row("sw-1", "jsonrag", RANKING, True),
    ]
    assert [(entry.rung, entry.questions, entry.every_field) for entry in kind_cells(rows)] == [("jsonrag", 2, 0.5)]


def graded_rows():
    """openapi-small: four replies, two whose grades match, one the judge called wrong, one the judge could not read, and
    one question that ran out of window with no reply. fhir: two replies whose grades match."""
    return [
        slice_row("agree-right", "jsonrag-context", MODEL_A, R),
        slice_row("agree-wrong", "jsonrag-context", MODEL_A, W),
        slice_row("judge-says-wrong", "jsonrag-context", MODEL_A, R, judge=W),
        slice_row("judge-unreadable", "jsonrag-context", MODEL_A, W, judge=UNREADABLE),
        slice_row("no-reply", "jsonrag-context", MODEL_A, RAN_OUT),
        slice_row("fh-right", "jsonrag-context", MODEL_A, R, fmt=TIED),
        slice_row("fh-wrong", "jsonrag-context", MODEL_A, W, fmt=TIED),
    ]


def test_agreement_counts_replies_whose_grades_match_per_format():
    found = {(entry.format, entry.graded, entry.agreed) for entry in agreements(graded_rows())}
    assert found == {(CHARTED, 4, 2), (TIED, 2, 2)}


def test_disagreements_are_the_replies_whose_grades_differ():
    assert {row.question for row in disagreements(graded_rows())} == {"judge-says-wrong", "judge-unreadable"}


OVERSIZE = "w-guru/oversize.json"


def costed_records():
    gold = UnitGold(places=(Place(document=OVERSIZE, pointer="/info"),))
    return QuestionRecords(
        seed=7,
        questions=(
            question("big-0", document=OVERSIZE, gold=gold, split="held_out"),
            question("big-1", document=OVERSIZE, gold=gold, split="held_out"),
            question("small-0", split="held_out"),
        ),
        dropped=(),
    )


def test_token_cost_averages_the_pasting_cost_over_an_oversize_documents_questions():
    """The whole document counted 140,000 and 150,000 tokens for the two questions on the oversize document, a mean of
    145,000; full jsonrag's 8,000 on the same questions and the fitting document's 5,000 are not pasting costs of an
    oversize document."""
    rows = [
        slice_row("big-0", "whole-document", MODEL_A, NO_FIT, kind="find_unit", given_tokens=140_000),
        slice_row("big-1", "whole-document", MODEL_A, NO_FIT, kind="find_unit", given_tokens=150_000),
        slice_row("big-0", "jsonrag-tools", MODEL_A, R, kind="find_unit", given_tokens=8000),
        slice_row("big-1", "jsonrag-tools", MODEL_A, R, kind="find_unit", given_tokens=8000),
        slice_row("small-0", "whole-document", MODEL_A, R, kind="find_unit", given_tokens=5000),
    ]
    found = [(cost.document, cost.questions, cost.tokens) for cost in token_costs(rows, costed_records())]
    assert found == [(OVERSIZE, 2, 145_000)]


def test_scatter_point_is_the_script_rate_averaged_over_models_over_all_questions():
    """The standard pipeline on openapi-small: model-a right on the deep-fact question and wrong on the find-unit one
    (0.5), model-b right on both (1.0), a mean of 0.75 over all questions; over the deep-fact question alone it would
    be 1.0."""
    rows = [
        slice_row("d-0", "standard", MODEL_A, R),
        slice_row("u-0", "standard", MODEL_A, W, kind="find_unit"),
        slice_row("d-0", "standard", MODEL_B, R),
        slice_row("u-0", "standard", MODEL_B, R, kind="find_unit"),
    ]
    rates = [point.rate for point in scatter_points(rows) if (point.format, point.arm) == (CHARTED, "standard")]
    assert rates == [pytest.approx(0.75)]


def test_scatter_is_svg():
    rows = [slice_row("d-0", "standard", MODEL_A, R), slice_row("d-0", "jq-agent", MODEL_A, W)]
    assert "<svg" in scatter(scatter_points(rows))
