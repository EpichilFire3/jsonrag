"""Whether a context holds what a question's gold asks for: the every-field score and the fraction beside it.

A field gold's fields all have to arrive; a find-the-unit gold arrives when any piece, a stub included, overlaps (is equal
to, inside or around) any of its units' pointers (the rule earlier experiments scored by, so figures stay comparable). A question with
an absence gold, or FHIR-AgentBench's own answer, has no retrieval gold and no score.
"""

from collections.abc import Sequence

from jsonrag.contracts import Frozen
from jsonrag_eval.question_gold import FieldGold, Gold, Place, UnitGold
from jsonrag_eval.scoring import overlaps
from jsonrag_eval.sweep_chunkers import Piece


class Arrival(Frozen):
    every_field: bool
    fraction: float


def retrieval_places(gold: Gold) -> tuple[Place, ...] | None:
    """The places a context must hold, or None for a gold retrieval has nothing to find for."""
    return gold.places if isinstance(gold, UnitGold | FieldGold) else None


def _holds_field(piece: Piece, place: Place, is_unit_gold: bool) -> bool:
    """A piece holds a place it contains, lies inside or is the same as. A stub names its unit and holds no value: it
    arrives a find-the-unit gold and never a field."""
    return (
        (piece.kind != "stub" or is_unit_gold)
        and piece.document == place.document
        and any(overlaps(pointer, place.pointer) for pointer in piece.pointers)
    )


def score_context(gold: Gold, context: Sequence[Piece]) -> Arrival | None:
    """None when the gold has no retrieval part."""
    places = retrieval_places(gold)
    if places is None:
        return None
    if isinstance(gold, UnitGold):
        arrived = any(_holds_field(piece, place, True) for place in places for piece in context)
        return Arrival(every_field=arrived, fraction=float(arrived))
    held = [any(_holds_field(piece, place, False) for piece in context) for place in places]
    return Arrival(every_field=all(held), fraction=sum(held) / len(held))
