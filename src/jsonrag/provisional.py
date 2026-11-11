"""Behaviour contracts of the provisional tier: public and typed, and free to change until the P1
verdict freezes them. They are the seams P1 measures, so freezing them first would fix an unmeasured
answer."""
from collections.abc import Collection, Sequence
from typing import Literal, NamedTuple, Protocol

from jsonrag.contracts import Frozen, Hit, Segment, UnitGraph


class Constraint(Frozen):
    """An explicit or extracted filter: an exact match on a filterable value, or a path prefix."""

    key: str
    value: str | int | float | bool
    match: Literal["exact", "prefix"] = "exact"


class Ranked(NamedTuple):
    position: int  # of the entry, in the order the retriever indexed them
    score: float


class PartitionStrategy(Protocol):
    """Selects or groups units of any family's unit graph into segments."""

    def partition(self, graph: UnitGraph) -> Sequence[Segment]: ...


class TextBuilder(Protocol):
    def build(self, segment: Segment, graph: UnitGraph) -> Sequence[str]:
        """The embedded text of a segment, read from its unit records; several for a multi-view builder."""
        ...


class Retriever(Protocol):
    def index(self, entries: Sequence[Sequence[str]]) -> None:
        """Entry i, one or more texts, becomes candidate i."""
        ...

    def retrieve(
        self,
        query: str,
        k: int,
        *,
        candidates: Collection[int],
        explicit: Sequence[Constraint],
        extracted: Sequence[Constraint],
    ) -> list[Ranked]:
        """The best k candidates, best first. The filters are inputs so that a store implemented as a
        retriever applies them itself rather than filtering after search."""
        ...


class Filter(Protocol):
    def extract(self, query: str) -> Sequence[Constraint]: ...

    def admits(self, hit: Hit, constraints: Sequence[Constraint]) -> bool: ...
