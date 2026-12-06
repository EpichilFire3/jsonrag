"""Whether a context holds what a question's gold asks for: the every-field score and the fraction beside it.

A field gold's fields all have to arrive; a find-the-unit gold arrives when any piece covers a pointer at or under any
of its units' pointers (the rule earlier experiments scored by, so figures stay comparable). A question with an absence
gold, or FHIR-AgentBench's own answer, has no retrieval gold and no score.
"""

from collections.abc import Sequence

from jsonrag.contracts import Frozen
from jsonrag.pointers import is_within
from jsonrag_eval.question_gold import FieldGold, Gold, Place, UnitGold
from jsonrag_eval.scoring import overlaps
from jsonrag_eval.sweep_chunkers import Piece


class Arrival(Frozen):
    every_field: bool
    fraction: float


def retrieval_places(gold: Gold) -> tuple[Place, ...] | None:
    """The places a context must hold, or None for a gold retrieval has nothing to find for."""
    return gold.places if isinstance(gold, UnitGold | FieldGold) else None


def _holds_field(piece: Piece, place: Place) -> bool:
    """A chunk holds a field it contains or lies inside; a stub holds no value."""
    return (
        piece.kind != "stub"
        and piece.document == place.document
        and any(overlaps(pointer, place.pointer) for pointer in piece.pointers)
    )


def _holds_unit(piece: Piece, place: Place) -> bool:
    """A piece covers a pointer at or under the unit's; a unit piece is a whole subtree, so one around the unit holds it."""
    if piece.document != place.document:
        return False
    return any(
        is_within(pointer, place.pointer) or (piece.kind == "unit" and is_within(place.pointer, pointer))
        for pointer in piece.pointers
    )


def score_context(gold: Gold, context: Sequence[Piece]) -> Arrival | None:
    """None when the gold has no retrieval part."""
    places = retrieval_places(gold)
    if places is None:
        return None
    if isinstance(gold, UnitGold):
        arrived = any(_holds_unit(piece, place) for place in places for piece in context)
        return Arrival(every_field=arrived, fraction=float(arrived))
    held = [any(_holds_field(piece, place) for piece in context) for place in places]
    return Arrival(every_field=all(held), fraction=sum(held) / len(held))
