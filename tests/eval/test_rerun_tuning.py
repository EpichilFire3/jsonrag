"""Run 1's tuning sweep and what it decides (jsonrag_eval.rerun_sweep, jsonrag_eval.sweep_chunkers.split_stored_text,
jsonrag_eval.rerun_product.PRODUCT_GRID): the standard default, k until full, jsonrag tuned chosen per format, check 1.

Spec items (final-comparison-rerun): Behaviour 12 (standard default: the stored text, RecursiveCharacterTextSplitter at
1,000 characters with overlap 200, until the 8,000-token budget is full; standard tuned's k takes 5, 10, 20 or until full),
13 (every retrieved Context at 8,000 tokens), 14 (jsonrag tuned picked per format by every-field at 8,000 tokens over 64
run-time settings; GeoJSON and FHIR take the setting best on the most shipped formats), 24 (check 1 passes when jsonrag
tuned is at least standard tuned on 2 of openapi-small, openapi-large, crd, cyclonedx), 27 (recall@5 and recall@10: "the
rank at which the first gold piece arrives ... so a filled budget cannot hide a weak ranking"; the epic orchestrator's
ruling of the ledger's "Round 3": both sides count the rank of the first gold-bearing piece in that side's ranked pool,
before the budget or cap cuts it, and a whole-document Context must not make every gold rank 1).

Every score is a literal of the test: rows are written by hand, and a format's score for a setting is the mean of its
questions' every-field arrivals. The jsonrag rung a row carries is read off one narrow sweep of a fixture document, since
the bundle does not name the rung values. No test reads the corpus or reaches the network.
"""

import json
import re
from typing import Literal

import pytest
from sweep_fixtures import (
    CERTS,
    FIRST_PIPELINE,
    LISTING_POINTER,
    NARROW,
    ROTATION_POINTER,
    build_sweeper,
    key,
    question,
    read_rung,
)

from jsonrag_eval.question_gold import Place, UnitGold
from jsonrag_eval.question_sets import SplitQuestion
from jsonrag_eval.rerun_product import PRODUCT_GRID
from jsonrag_eval.rerun_sweep import (
    STANDARD_DEFAULT,
    ProductChoice,
    ProductChoices,
    check_one,
    choose_product,
    recall,
    scope_rows,
)
from jsonrag_eval.sweep import Row, Selection, first_gold
from jsonrag_eval.sweep_choice import Choice, Choices, Setting
from jsonrag_eval.sweep_chunkers import STORED_TEXT, Piece, split_stored_text

SETTING_A = PRODUCT_GRID[0]
SETTING_B = PRODUCT_GRID[1]
JSONRAG_ONLY = Selection(standard=(), has_recipe=False, has_jsonrag=True)


# The stored-text splitter: 1,000 characters, overlap 200 (Behaviour 12).


def two_strings(first, second):
    """A JSON list of two strings: the only space in the text sits between them, so the splitter can cut only there."""
    return '["' + "x" * first + '", "' + "y" * second + '"]'


@pytest.mark.parametrize(
    ("text", "pieces"),
    [
        # 500 + 492 + 8 characters of punctuation and space: 1,000 characters, one chunk.
        pytest.param(two_strings(500, 492), 1, id="at-1000-characters"),
        # One character more: 1,001 characters, cut at the space into two chunks.
        pytest.param(two_strings(500, 493), 2, id="at-1001-characters"),
    ],
)
def test_stored_text_splitter_cuts_a_text_past_1000_characters(text, pieces):
    assert len(text) in (1000, 1001)
    assert len(split_stored_text("crd/strings.json", text)) == pieces


def test_stored_text_splitter_overlaps_consecutive_chunks_by_up_to_200_characters():
    # 150 words of 9 characters each ('["w0001",' then ' "w0002",' ...): the first chunk holds 111 of them (999
    # characters); the second starts with as many of the first chunk's last words as fit in 200 characters: 22 (198).
    text = "[" + ", ".join(f'"w{index:04d}"' for index in range(1, 151)) + "]"
    assert len(text) == 1350
    pieces = split_stored_text("crd/words.json", text)
    assert len(pieces) == 2
    words = [set(re.findall(r"w\d{4}", piece.text)) for piece in pieces]
    assert len(words[0] & words[1]) == 22


# The sweep's rows of one scope (Behaviour 12, 13, 14).


@pytest.fixture
def scope(tmp_path, hash_embedder, no_hosted_endpoint):
    """The rows of one tuning question under the first standard pipeline and the first product setting."""
    sweeper = build_sweeper(tmp_path, hash_embedder)
    return list(scope_rows(sweeper, [question("q-unit")], pipelines=(FIRST_PIPELINE,), grid=(SETTING_A,)))


def test_standard_pipeline_is_scored_at_k_5_10_20_and_until_full(scope):
    ks = {row.k for row in scope if (row.chunker, row.size, row.ranking) == key(FIRST_PIPELINE)}
    assert ks == {5, 10, 20, "until_full"}


def test_every_question_has_one_standard_default_row_at_8000_tokens(scope):
    assert [(row.question, row.budget) for row in scope if row.chunker == STORED_TEXT] == [("q-unit", 8000)]


def test_every_row_of_the_sweep_is_scored_at_8000_tokens(scope):
    assert {row.budget for row in scope} == {8000}


def test_each_product_setting_given_has_one_row_per_question(scope):
    assert [row.question for row in scope if row.setting == SETTING_A] == ["q-unit"]


# The product grid (Behaviour 14).


def test_product_grid_has_64_distinct_settings():
    assert (len(PRODUCT_GRID), len(set(PRODUCT_GRID))) == (64, 64)


def test_product_grid_has_two_hybrid_fusion_weights_and_two_rankings_without_one():
    weights = [None if setting.fusion_weight is None else round(setting.fusion_weight, 2) for setting in PRODUCT_GRID]
    counts = {weight: weights.count(weight) for weight in set(weights)}
    # dense and lexical (2 x 16 cells) carry no weight; hybrid at 0.5 and at 0.75 carry 16 cells each.
    assert counts == {None: 32, 0.5: 16, 0.75: 16}


def test_product_grid_takes_result_caps_10_20_40_and_one_more():
    caps = {setting.result_cap for setting in PRODUCT_GRID}
    assert ({10, 20, 40} <= caps, len(caps)) == (True, 4)


def test_product_grid_turns_whole_document_and_the_rest_unit_on_and_off():
    switches = {(setting.whole_document, setting.rest_unit) for setting in PRODUCT_GRID}
    assert switches == {(True, True), (True, False), (False, True), (False, False)}


# Choosing jsonrag tuned (Behaviour 14).


@pytest.fixture(scope="module")
def probe(tmp_path_factory, make_hash_embedder, refuse_connections):
    """One jsonrag row of a narrow sweep behind the network guard: the rung and ranking a product row carries."""
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        sweeper = build_sweeper(tmp_path_factory.mktemp("probe"), make_hash_embedder())
        return next(iter(sweeper.rows(question("rung-probe"), JSONRAG_ONLY)))


def product_rows(probe, fmt, setting, arrivals, *, split: Literal["tuning", "held_out"] = "tuning", budget=8000):
    """One jsonrag row per question of fmt at a setting: question i arrives when arrivals[i] is true."""
    return [
        Row(
            question=f"{fmt}-q{index}",
            format=fmt,
            kind="find_unit",
            split=split,
            rung=probe.rung,
            chunker=None,
            size=None,
            ranking=probe.ranking,
            budget=budget,
            k=None,
            every_field=arrived,
            fraction=float(arrived),
            note=None,
            setting=setting,
            first_gold=1 if arrived else None,
        )
        for index, arrived in enumerate(arrivals)
    ]


def by_format(choices):
    return {choice.format: choice for choice in choices.choices}


def test_jsonrag_tuned_is_the_setting_with_the_highest_every_field_score_on_the_format(probe):
    rows = [
        *product_rows(probe, "crd", SETTING_A, [True, False]),
        *product_rows(probe, "crd", SETTING_B, [True, True]),
    ]
    chosen = by_format(choose_product(rows))["crd"]
    assert (chosen.setting, chosen.basis) == (SETTING_B, "tuned")


def test_jsonrag_tuned_is_chosen_at_the_8000_token_budget(probe):
    # At 2,000 tokens setting A would score 2 of 2; at 8,000 tokens it scores 0 against B's 1 of 2.
    rows = [
        *product_rows(probe, "crd", SETTING_A, [True, True], budget=2000),
        *product_rows(probe, "crd", SETTING_A, [False, False]),
        *product_rows(probe, "crd", SETTING_B, [True, False]),
    ]
    assert by_format(choose_product(rows))["crd"].setting == SETTING_B


@pytest.mark.parametrize("fmt", ["geojson", "fhir"])
def test_format_without_tuning_rows_takes_the_setting_best_on_the_most_shipped_formats(probe, fmt):
    # A wins openapi-small and crd (2 of 4 against 1 of 4), B wins cyclonedx (4 of 4 against 0). Mean score: A
    # (0.5 + 0.5 + 0) / 3 = 1/3, B (0.25 + 0.25 + 1) / 3 = 1/2, so a choice by mean would take B.
    rows = [
        *product_rows(probe, "openapi-small", SETTING_A, [True, True, False, False]),
        *product_rows(probe, "openapi-small", SETTING_B, [True, False, False, False]),
        *product_rows(probe, "crd", SETTING_A, [True, True, False, False]),
        *product_rows(probe, "crd", SETTING_B, [True, False, False, False]),
        *product_rows(probe, "cyclonedx", SETTING_A, [False, False, False, False]),
        *product_rows(probe, "cyclonedx", SETTING_B, [True, True, True, True]),
    ]
    chosen = by_format(choose_product(rows))[fmt]
    assert (chosen.setting, chosen.basis) == (SETTING_A, "most shipped formats")


def test_jsonrag_tuned_choice_refuses_a_held_out_row(probe):
    rows = [
        *product_rows(probe, "crd", SETTING_A, [True, False]),
        *product_rows(probe, "crd", SETTING_B, [True], split="held_out"),
    ]
    with pytest.raises(ValueError, match=r"(?i)held"):
        choose_product(rows)


# Check 1 (Behaviour 24).


def standard_choices(scores):
    return Choices(
        choices=tuple(
            Choice(
                format=fmt, setting=Setting(pipeline=FIRST_PIPELINE, k=10), basis="tuned", every_field=score, wins=None
            )
            for fmt, score in scores.items()
        )
    )


def product_choices(scores):
    return ProductChoices(
        choices=tuple(
            ProductChoice(format=fmt, setting=SETTING_A, basis="tuned", every_field=score, wins=None)
            for fmt, score in scores.items()
        )
    )


STANDARD_SCORES = {"openapi-small": 0.5, "openapi-large": 0.5, "crd": 0.5, "cyclonedx": 0.25}


@pytest.mark.parametrize(
    ("jsonrag", "passed"),
    [
        # Holds on openapi-small (equal) and openapi-large (above): 2 of 4, the bound.
        pytest.param({"openapi-small": 0.5, "openapi-large": 0.75, "crd": 0.25, "cyclonedx": 0.0}, True, id="2-of-4"),
        # Holds on openapi-small alone: 1 of 4, one under the bound.
        pytest.param({"openapi-small": 0.5, "openapi-large": 0.25, "crd": 0.25, "cyclonedx": 0.0}, False, id="1-of-4"),
    ],
)
def test_check_one_passes_when_jsonrag_tuned_holds_on_2_of_4_formats(jsonrag, passed):
    check = check_one(standard_choices(STANDARD_SCORES), product_choices(jsonrag))
    assert (check.name, check.needed, check.passed) == ("check 1", 2, passed)


def test_check_one_records_the_four_formats_figures():
    jsonrag = {"openapi-small": 0.5, "openapi-large": 0.75, "crd": 0.25, "cyclonedx": 0.0}
    check = check_one(standard_choices(STANDARD_SCORES), product_choices(jsonrag))
    figures = {(figure.format, figure.jsonrag, figure.standard, figure.holds) for figure in check.figures}
    assert figures == {
        ("openapi-small", 0.5, 0.5, True),
        ("openapi-large", 0.75, 0.5, True),
        ("crd", 0.25, 0.5, False),
        ("cyclonedx", 0.0, 0.25, False),
    }


# The rank at which the first gold piece arrives (Behaviour 27 and the ruling of "Round 3").


def unit_piece(pointer):
    return Piece(document=CERTS, pointers=(pointer,), text=f"the unit at {pointer}", tokens=8, kind="unit")


def test_first_gold_is_the_rank_of_the_first_piece_holding_a_gold_place():
    # The unit question's gold is the rotation operation; two other units are ranked above it.
    ranked = [unit_piece(LISTING_POINTER), unit_piece("/info"), unit_piece(ROTATION_POINTER)]
    assert first_gold(question("q-rank"), ranked) == 3


RANKED = "w-guru/ranked.json"
QUERY = "alpha beta gamma delta"


def ranked_operation(path, operation_id, summary):
    operation = {"operationId": operation_id, "summary": summary, "responses": {"200": {"description": "OK"}}}
    return {path: {"post": operation}}


# Three operations of the same shape. Under a lexical ranking of QUERY, the first holds two of its words, the second one
# word twice, the third one word once: the gold, the third, arrives at rank 3 of the units. The whole document is a few
# hundred tokens, far inside 8,000.
RANKED_DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "Ranked fixture", "version": "1.0.0"},
    "paths": {
        **ranked_operation("/one", "callOne", "alpha beta kappa lambda"),
        **ranked_operation("/two", "callTwo", "gamma gamma omega theta"),
        **ranked_operation("/three", "callThree", "delta sigma upsilon zeta"),
    },
}
RANKED_QUESTION = SplitQuestion(
    id="q-ranked",
    format="openapi-small",
    kind="find_unit",
    text=QUERY,
    document=RANKED,
    source="subagent",
    gold=UnitGold(places=(Place(document=RANKED, pointer="/paths/~1three/post"),)),
    split="tuning",
)
# The product grid's lexical cell (the ranking that is neither the embedding ranking nor a weighted hybrid) that passes a
# fitting document whole, without the rest-of-document unit.
WHOLE_LEXICAL = next(
    setting
    for setting in PRODUCT_GRID
    if setting.ranking != STANDARD_DEFAULT.ranking
    and setting.fusion_weight is None
    and setting.whole_document
    and not setting.rest_unit
)


@pytest.fixture
def whole_document_row(tmp_path, hash_embedder, no_hosted_endpoint):
    """The product row of the ranked question at the whole-document lexical setting and 8,000 tokens. The arrangement is
    checked: the whole document reached the Context (every gold field arrived)."""
    sweeper = build_sweeper(tmp_path, hash_embedder)
    (tmp_path / "corpus" / RANKED).write_text(json.dumps(RANKED_DOCUMENT), encoding="utf-8")
    (row,) = list(sweeper.product_rows([RANKED_QUESTION], WHOLE_LEXICAL, 8000))
    assert row.every_field is True
    return row


def test_product_row_counts_the_gold_rank_among_the_units_when_the_whole_document_fits(whole_document_row):
    assert whole_document_row.first_gold == 3


@pytest.fixture(scope="module")
def standard_rung(tmp_path_factory, make_hash_embedder, refuse_connections):
    """The rung a standard pipeline row carries, from a narrow sweep behind the network guard."""
    with pytest.MonkeyPatch.context() as patch:
        refuse_connections(patch)
        return read_rung(tmp_path_factory.mktemp("rung"), make_hash_embedder(), NARROW)


def standard_tuned_row(rung, index, every_field, rank):
    """A crd row at standard tuned's setting (the first pipeline at k 10, 8,000 tokens), its gold first at `rank`."""
    return Row(
        question=f"crd-q{index}",
        format="crd",
        kind="find_unit",
        split="tuning",
        rung=rung,
        chunker=FIRST_PIPELINE.chunker,
        size=FIRST_PIPELINE.size,
        ranking=FIRST_PIPELINE.ranking,
        budget=8000,
        k=10,
        every_field=every_field,
        fraction=float(every_field),
        note=None,
        first_gold=rank,
    )


def test_recall_counts_a_question_by_its_first_gold_rank_not_by_its_context(standard_rung):
    # Gold first at rank 3 (in the context), 7 (cut by the budget), never, and 9 (in the context: a filled budget held
    # it). Recall@5 holds 1 of 4, recall@10 3 of 4, every-field 2 of 4.
    rows = [
        standard_tuned_row(standard_rung, 0, True, 3),
        standard_tuned_row(standard_rung, 1, False, 7),
        standard_tuned_row(standard_rung, 2, False, None),
        standard_tuned_row(standard_rung, 3, True, 9),
    ]
    figures = {
        (item.at_5, item.at_10, item.every_field)
        for item in recall(rows, standard_choices({"crd": 0.5}), product_choices({"crd": 0.5}))
        if item.format == "crd" and item.questions == 4
    }
    # Quarters are exact in binary floating point, so the set compares them as written.
    assert figures == {(0.25, 0.75, 0.5)}
