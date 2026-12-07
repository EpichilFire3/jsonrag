"""What the slice runs and what it projects (jsonrag_eval.slice_run): its formats, arms and models, the per-kind quotas,
the seeded draw of questions, the dry run's coverage check, and the held-out run's projected spend beside the cap.

Spec items (final-comparison): Behaviour 6 (five arms), 10 (the Stripe bonus answers 20 held-out questions), 12 (six
formats; Postman and SARIF are retrieval-only), 20 (40 held-out questions per format, 8 of each kind; a dry run sized at
20% of the main slice), 24 (two answering models), 26 (the judge grades no answer of its own model), 31 (a rerun takes
the held-out set again); Addendum 1 clarification 7 (a seeded draw, so a rerun takes the same questions); the ticket's
criterion that the dry run covers every shipped format, arm and model and writes the held-out run's projected spend
beside the cap; the ticket's "OpenAPI small from W-GURU only".

Question records are built by hand over fixture document names; no held-out record of the real set is read. Rows for the
projection are built by hand with the costs each test states.
"""

import pytest
from sweep_fixtures import question

from jsonrag_eval.question_sets import RETRIEVAL_ONLY, UNSEEN, QuestionRecords, Shortfall
from jsonrag_eval.slice_arms import ARMS
from jsonrag_eval.slice_run import (
    ANSWERING,
    DEEPSEEK,
    FORMATS,
    JUDGE,
    Missing,
    Row,
    bonus_quota,
    draw,
    dry_quota,
    main_quota,
    missing,
    project,
)

ONE_KIND = {"find_unit": 8}


def records_of(*questions):
    return QuestionRecords(seed=7, questions=questions, dropped=())


def held_out(identifier, document="w-guru/certs.json"):
    return question(identifier, document=document, split="held_out")


def draw_held_out(records):
    return draw(records, "held_out", lambda fmt: ONE_KIND, formats=("openapi-small",))


def slice_row(fmt, *, cost, judge_cost, arm=ARMS[0], model=DEEPSEEK):
    return Row(
        question=f"{fmt}-q1",
        format=fmt,
        kind="deep_fact",
        split="tuning",
        arm=arm,
        model=model,
        outcome="wrong",
        script_grade="wrong",
        judge_grade="unreadable",
        reply="I could not find that.",
        judge_reply="No verdict.",
        given_tokens=100,
        prompt_tokens=120,
        output_tokens=10,
        judge_prompt_tokens=80,
        judge_output_tokens=5,
        cost=cost,
        judge_cost=judge_cost,
        llm_calls=1,
        calls=(),
        providers=("StubAnswers",),
        note=None,
    )


def test_slice_has_five_arms():
    assert len(ARMS) == 5


def test_slice_has_two_answering_models():
    assert len(ANSWERING) == 2


def test_judge_is_not_an_answering_model():
    assert JUDGE not in ANSWERING


def test_slice_covers_six_formats_and_geojson_is_the_one_unseen():
    assert (set(FORMATS), set(FORMATS) & set(UNSEEN), len(FORMATS) * 40) == (
        {"openapi-small", "openapi-large", "crd", "cyclonedx", "fhir", "geojson"},
        {"geojson"},
        240,
    )


def test_slice_formats_hold_no_retrieval_only_format():
    assert set(FORMATS) & set(RETRIEVAL_ONLY) == set()


def test_main_quota_draws_eight_of_each_kind():
    assert set(main_quota("openapi-small").values()) == {8}


def test_main_quota_draws_forty_questions_of_a_format():
    assert sum(main_quota("openapi-small").values()) == 40


def test_dry_quota_draws_eight_questions_of_a_format():
    # 20% of the main slice's 40 questions of a format.
    assert sum(dry_quota(7)("openapi-small").values()) == 8


def test_bonus_quota_draws_twenty_questions():
    assert sum(bonus_quota(FORMATS[0]).values()) == 20


def test_draw_takes_the_quota_of_a_kind():
    records = records_of(*(held_out(f"q{number}") for number in range(9)))
    assert len(draw_held_out(records).ids) == 8


def test_draw_lists_a_kind_short_of_its_quota():
    drawn = draw_held_out(records_of(*(held_out(f"q{number}") for number in range(7))))
    assert (len(drawn.ids), list(drawn.short)) == (
        7,
        [Shortfall(format="openapi-small", kind="find_unit", have=7, need=8)],
    )


def test_draw_is_the_same_on_a_rerun():
    records = records_of(*(held_out(f"q{number}") for number in range(12)))
    assert draw_held_out(records).ids == draw_held_out(records).ids


def test_draw_of_openapi_small_takes_w_guru_questions_only():
    records = records_of(
        held_out("guru-1"),
        held_out("guru-2"),
        held_out("soc-1", document="w-soc/certs.json"),
        held_out("rest-1", document="w-rest/certs.json"),
    )
    assert sorted(draw_held_out(records).ids) == ["guru-1", "guru-2"]


def test_held_out_draw_takes_no_tuning_question():
    records = records_of(*(question(f"q{number}", split="tuning") for number in range(3)))
    assert draw_held_out(records).ids == ()


def test_missing_names_a_combination_with_no_row():
    assert missing([], ("openapi-small",), ARMS[:1], (DEEPSEEK,)) == [Missing("openapi-small", ARMS[0], DEEPSEEK)]


def test_missing_is_empty_when_every_combination_has_a_row():
    rows = [
        slice_row("openapi-small", cost=0.0, judge_cost=0.0, arm=arm, model=model)
        for arm in ARMS
        for model in ANSWERING
    ]
    assert missing(rows, ("openapi-small",), ARMS, ANSWERING) == []


@pytest.fixture
def dry_rows():
    """One row per dry (shipped) format of the slice under one arm and model, USD 0.006 to answer and 0.004 to judge."""
    return [slice_row(fmt, cost=0.006, judge_cost=0.004) for fmt in FORMATS if fmt not in UNSEEN]


def test_projection_spreads_the_dry_mean_over_forty_questions_of_every_format(dry_rows):
    # USD 0.01 a row, 40 questions, 6 formats (the unseen one at the dry formats' mean): USD 2.40.
    assert project(dry_rows, logged=1.0, cap=8.0).held_out_usd == pytest.approx(2.4)


def test_projection_adds_the_logged_spend(dry_rows):
    assert project(dry_rows, logged=1.0, cap=8.0).projected_total_usd == pytest.approx(3.4)


def test_projection_is_written_beside_the_cap(dry_rows):
    assert project(dry_rows, logged=1.0, cap=8.0).cap_usd == pytest.approx(8.0)


@pytest.mark.parametrize(
    ("logged", "is_within"),
    [
        pytest.param(1.0, True, id="3.40-within-8.00"),
        pytest.param(6.0, False, id="8.40-past-8.00"),
    ],
)
def test_projection_says_whether_it_is_within_the_cap(dry_rows, logged, is_within):
    assert project(dry_rows, logged=logged, cap=8.0).is_within_cap is is_within
