"""Scoring a context and assembling one (jsonrag_eval.sweep_scoring.score_context, jsonrag_eval.sweep_rungs.assemble).

Spec items (final-comparison): the ticket's criterion that a find-the-unit question counts as arrived when any piece in
the context covers a pointer at or under its unit's pointer; Data flow, Retrieval sweep 4 (pieces are added in rank
order until k pieces or the budget is reached, whichever comes first) and 5 (whether every gold field reached the
context, with the fraction of gold fields that arrived beside it); Addendum 1 Clarification 3 (absent and null questions
and FHIR questions without a field pointer have no retrieval gold) and Clarification 4 (assembly stops at the first piece
that would pass the budget, or at k pieces).

What a piece covers follows Piece's contract: a `chunk` covers the pointers it names, each a minimal pointer and so the
whole subtree under it; a `unit` covers everything under its pointer; a `stub` names its unit and holds no value.
Pointers are compared by whole reference tokens, so /paths/~1a/getter is not under /paths/~1a/get.
"""

import pytest

from jsonrag_eval.question_gold import AbsenceGold, BenchmarkGold, FieldGold, Place, UnitGold
from jsonrag_eval.sweep_chunkers import Piece
from jsonrag_eval.sweep_rungs import assemble
from jsonrag_eval.sweep_scoring import score_context

DOC = "w-guru/pets.json"
OTHER_DOC = "w-guru/stores.json"
UNIT = "/paths/~1pets/get"
FIELD_A = "/paths/~1pets/get/summary"
FIELD_B = "/paths/~1pets/get/operationId"


def piece(*pointers, kind="chunk", document=DOC, tokens=10, text="piece"):
    return Piece(document=document, pointers=pointers, text=text, tokens=tokens, kind=kind)


FIND_THE_UNIT = UnitGold(places=(Place(document=DOC, pointer=UNIT),))
TWO_FIELDS = FieldGold(
    places=(Place(document=DOC, pointer=FIELD_A), Place(document=DOC, pointer=FIELD_B)),
    answer=["list the pets", "listPets"],
)


@pytest.mark.parametrize(
    ("context", "arrived"),
    [
        pytest.param([piece(UNIT)], True, id="chunk-at-the-unit-pointer"),
        pytest.param([piece(f"{UNIT}/responses/200/description")], True, id="chunk-under-the-unit-pointer"),
        pytest.param([piece("/paths/~1pets")], True, id="chunk-covering-the-unit-subtree-whole"),
        pytest.param([piece(UNIT, kind="unit")], True, id="unit-piece-at-the-unit-pointer"),
        pytest.param([piece("/paths/~1pets/post")], False, id="sibling-unit"),
        pytest.param([piece("/paths/~1pets/getter")], False, id="sibling-key-with-the-unit-key-as-prefix"),
        pytest.param([piece(UNIT, document=OTHER_DOC)], False, id="same-pointer-in-another-document"),
        pytest.param([piece("/info/title"), piece(f"{UNIT}/summary")], True, id="second-piece-covers-it"),
        pytest.param([], False, id="empty-context"),
    ],
)
def test_find_the_unit_arrival_follows_the_unit_pointer(context, arrived):
    assert score_context(FIND_THE_UNIT, context).every_field is arrived


def test_find_the_unit_with_two_unit_places_arrives_when_either_is_covered():
    gold = UnitGold(places=(Place(document=DOC, pointer=UNIT), Place(document=DOC, pointer="/paths/~1pets/post")))
    assert score_context(gold, [piece("/paths/~1pets/post/summary")]).every_field is True


@pytest.mark.parametrize(
    ("context", "every_field", "fraction"),
    [
        pytest.param([piece(FIELD_A, FIELD_B)], True, 1.0, id="both-fields-in-one-chunk"),
        pytest.param([piece(FIELD_A), piece(FIELD_B)], True, 1.0, id="both-fields-in-two-chunks"),
        pytest.param([piece(FIELD_A)], False, 0.5, id="one-of-two-fields"),
        pytest.param([piece("/info/title")], False, 0.0, id="neither-field"),
        pytest.param([piece(UNIT, kind="unit")], True, 1.0, id="unit-piece-holding-both-fields"),
        pytest.param([piece(UNIT, kind="stub")], False, 0.0, id="stub-of-the-unit-holds-no-value"),
        pytest.param([piece(FIELD_A, FIELD_B, document=OTHER_DOC)], False, 0.0, id="fields-of-another-document"),
        pytest.param([], False, 0.0, id="empty-context"),
    ],
)
def test_field_gold_scores_every_field_and_the_fraction_that_arrived(context, every_field, fraction):
    arrival = score_context(TWO_FIELDS, context)
    assert (arrival.every_field, arrival.fraction) == (every_field, pytest.approx(fraction))


@pytest.mark.parametrize(
    "gold",
    [
        pytest.param(AbsenceGold(key="deprecated", state="absent"), id="absent"),
        pytest.param(AbsenceGold(key="summary", state="null"), id="null"),
        pytest.param(BenchmarkGold(answer="72 bpm"), id="benchmark-answer"),
    ],
)
def test_gold_with_no_retrieval_part_has_no_score(gold):
    assert score_context(gold, [piece(UNIT, kind="unit")]) is None


def ranked(*tokens):
    """Pieces in rank order, named p1, p2, ... by rank, each of the tokens given."""
    return [piece(f"/items/{rank}", tokens=count, text=f"p{rank}") for rank, count in enumerate(tokens, start=1)]


@pytest.mark.parametrize(
    ("pieces", "k", "budget", "expected"),
    [
        pytest.param(
            ranked(100, 100, 100, 100, 100, 100), 5, 8000, ["p1", "p2", "p3", "p4", "p5"], id="k-reached-first"
        ),
        pytest.param(ranked(100, 100, 100, 100, 100), 5, 8000, ["p1", "p2", "p3", "p4", "p5"], id="exactly-k-pieces"),
        pytest.param(ranked(900, 900, 900), 20, 2000, ["p1", "p2"], id="budget-reached-first"),
        pytest.param(ranked(1000, 1000, 1), 20, 2000, ["p1", "p2"], id="pieces-filling-the-budget-exactly"),
        pytest.param(ranked(1500, 600, 100), 20, 2000, ["p1"], id="stops-at-the-first-piece-that-would-pass"),
        pytest.param(ranked(2001, 10), 20, 2000, [], id="first-piece-over-the-budget"),
        pytest.param(ranked(), 5, 2000, [], id="empty-ranking"),
    ],
)
def test_context_is_assembled_in_rank_order_to_k_pieces_or_the_budget(pieces, k, budget, expected):
    assert [chosen.text for chosen in assemble(pieces, k, budget)] == expected
