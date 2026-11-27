"""Behaviour contracts of the provisional tier: public and typed, and free to change until the P1
verdict freezes them. They are the seams P1 measures, so freezing them first would fix an unmeasured
answer."""

from collections.abc import Collection, Mapping, Sequence
from typing import Literal, NamedTuple, Protocol

from pydantic import Field

from jsonrag.contracts import Frozen, Leaf, Segment, UnitGraph


class Constraint(Frozen):
    """An explicit or extracted filter: an exact match on a filterable value, or a path prefix."""

    key: str
    value: str | int | float | bool
    match: Literal["exact", "prefix"] = "exact"


class Entry(Frozen):
    """A candidate as a retriever indexes it: its embedded texts, one per view, and its filterable
    values by constraint key. For a segment of units those are its unit records' F-class values and
    F-class inherited values; for a chunk, its producer supplies them."""

    texts: tuple[str, ...] = Field(min_length=1)
    filterable: dict[str, tuple[Leaf, ...]] = Field(default_factory=dict)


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
    def index(self, entries: Sequence[Entry]) -> None:
        """Entry i becomes candidate i."""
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
        """The best k candidates meeting every constraint, best first. The filters are inputs so that a
        store implemented as a retriever applies them itself rather than filtering after search."""
        ...


class Filter(Protocol):
    def extract(self, query: str) -> Sequence[Constraint]: ...

    def admits(self, filterable: Mapping[str, tuple[Leaf, ...]], constraints: Sequence[Constraint]) -> bool:
        """Whether a candidate with these filterable values meets every constraint."""
        ...
