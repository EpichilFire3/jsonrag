"""Choosing each format's best standard pipeline from tuning rows (jsonrag_eval.sweep_choice.choose).

Spec items (final-comparison): Behaviour 3 (the best standard pipeline per format is chosen over chunker, chunk size,
ranking and top-k, at the 8,000-token budget, on the score that requires every gold field to arrive; GeoJSON, which has no tuning
set, takes the configuration best on the most shipped formats' tuning sets, ties broken by its
mean tuning score over the shipped formats), Behaviour 11 (seven shipped formats and one unseen one), and the ticket's
criterion that no choice is changed by held-out results.

The rows are written by hand, so every score is a literal of the test: a format's score for a setting is the mean of its
questions' every-field arrivals at that setting. The rung a standard row carries is read off one narrow sweep of a
fixture document (sweep_fixtures), since the bundle does not name the rung values.
"""

import pytest
from sweep_fixtures import FIRST_PIPELINE, NARROW, SECOND_PIPELINE, format_rows, key, read_rung, scored_row

from jsonrag_eval.question_sets import SHIPPED, UNSEEN
from jsonrag_eval.sweep_choice import choose


@pytest.fixture(scope="module")
def standard(tmp_path_factory, make_hash_embedder, refuse_connections):
    """The rung value of a standard pipeline row, from a narrow sweep behind the network guard."""
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        return read_rung(tmp_path_factory.mktemp("rung"), make_hash_embedder(), NARROW)


def by_format(choices):
    return {choice.format: choice for choice in choices.choices}


def test_a_shipped_format_with_tuning_rows_gets_a_tuned_choice_and_every_other_format_a_most_shipped_choice(
    standard,
):
    # Only CRD has tuning rows: the other shipped formats (FHIR, whose questions carry no retrieval gold, among them)
    # and the unseen format take the configuration best on the most shipped formats.
    rows = format_rows(standard, "crd", FIRST_PIPELINE, [True, False])
    choices = choose(rows)
    assert {(choice.format, choice.basis) for choice in choices.choices} == {("crd", "tuned")} | {
        (fmt, "most shipped formats") for fmt in (*SHIPPED, *UNSEEN) if fmt != "crd"
    }


def test_choice_is_made_at_the_8000_token_budget(standard):
    # Over every budget the first pipeline would score 4 of 6; at 8,000 tokens it scores 0 against the second's 1 of 2.
    rows = [
        *format_rows(standard, "crd", FIRST_PIPELINE, [True, True], budget=2000),
        *format_rows(standard, "crd", FIRST_PIPELINE, [True, True], budget=4000),
        *format_rows(standard, "crd", FIRST_PIPELINE, [False, False], budget=8000),
        *format_rows(standard, "crd", SECOND_PIPELINE, [True, False], budget=8000),
    ]
    chosen = by_format(choose(rows))["crd"].setting
    assert (key(chosen.pipeline), chosen.k) == (key(SECOND_PIPELINE), 10)


def test_choice_ranks_on_the_every_field_score_not_the_fraction(standard):
    # The first pipeline brings 90% of the fields of both questions and every field of neither (fraction 0.9, score 0);
    # the second brings every field of one question (fraction 0.5, score 0.5).
    rows = [
        scored_row(standard, "crd-q0", "crd", FIRST_PIPELINE, False, fraction=0.9),
        scored_row(standard, "crd-q1", "crd", FIRST_PIPELINE, False, fraction=0.9),
        scored_row(standard, "crd-q0", "crd", SECOND_PIPELINE, True, fraction=1.0),
        scored_row(standard, "crd-q1", "crd", SECOND_PIPELINE, False, fraction=0.0),
    ]
    chosen = by_format(choose(rows))["crd"].setting
    assert key(chosen.pipeline) == key(SECOND_PIPELINE)


def test_choice_is_made_over_top_k_as_well_as_the_pipeline(standard):
    rows = [
        *format_rows(standard, "crd", FIRST_PIPELINE, [False, False], k=5),
        *format_rows(standard, "crd", FIRST_PIPELINE, [True, True], k=20),
        *format_rows(standard, "crd", SECOND_PIPELINE, [True, False], k=10),
    ]
    chosen = by_format(choose(rows))["crd"].setting
    assert (key(chosen.pipeline), chosen.k) == (key(FIRST_PIPELINE), 20)


def unseen_settings(choices):
    return {
        (choice.format, key(choice.setting.pipeline), choice.setting.k)
        for choice in choices.choices
        if choice.format == "geojson"
    }


def test_unseen_formats_take_the_configuration_best_on_the_most_shipped_formats(standard):
    # The first pipeline wins CRD and CycloneDX (2 of 3 against 1 of 3), the second wins SARIF (3 of 3 against 0).
    # Mean tuning score: first (2/3 + 2/3 + 0) / 3 = 4/9, second (1/3 + 1/3 + 1) / 3 = 5/9, so a choice by mean alone
    # would take the second.
    rows = [
        *format_rows(standard, "crd", FIRST_PIPELINE, [True, True, False]),
        *format_rows(standard, "crd", SECOND_PIPELINE, [True, False, False]),
        *format_rows(standard, "cyclonedx", FIRST_PIPELINE, [True, True, False]),
        *format_rows(standard, "cyclonedx", SECOND_PIPELINE, [True, False, False]),
        *format_rows(standard, "sarif", FIRST_PIPELINE, [False, False, False]),
        *format_rows(standard, "sarif", SECOND_PIPELINE, [True, True, True]),
    ]
    assert unseen_settings(choose(rows)) == {("geojson", key(FIRST_PIPELINE), 10)}


def test_unseen_formats_break_a_tie_in_wins_by_mean_tuning_score(standard):
    # Each pipeline wins one format: the second CRD (1 against 0), the first CycloneDX (1 against 0.5). Mean tuning
    # score: first (0 + 1) / 2 = 0.5, second (1 + 0.5) / 2 = 0.75. The winner is the pipeline given second.
    rows = [
        *format_rows(standard, "crd", FIRST_PIPELINE, [False, False]),
        *format_rows(standard, "crd", SECOND_PIPELINE, [True, True]),
        *format_rows(standard, "cyclonedx", FIRST_PIPELINE, [True, True]),
        *format_rows(standard, "cyclonedx", SECOND_PIPELINE, [True, False]),
    ]
    assert unseen_settings(choose(rows)) == {("geojson", key(SECOND_PIPELINE), 10)}


def test_choice_refuses_a_held_out_row(standard):
    rows = [
        *format_rows(standard, "crd", FIRST_PIPELINE, [True, False]),
        scored_row(standard, "crd-held", "crd", SECOND_PIPELINE, True, fraction=1.0, split="held_out"),
    ]
    with pytest.raises(ValueError, match=r"(?i)held"):
        choose(rows)


def test_sweep_formats_are_seven_shipped_and_one_unseen():
    named_shipped = {"openapi-small", "postman", "crd", "cyclonedx", "sarif", "fhir"}
    assert (len(set(SHIPPED)), named_shipped <= set(SHIPPED), set(UNSEEN)) == (7, True, {"geojson"})
