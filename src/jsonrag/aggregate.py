"""Aggregation: counts, sum, mean and nearest-rank percentiles of the values of a key over a selection of units, grouped
by the values of another key.

A value belongs to the innermost unit around it, which is the unit the leaf table writes in its `unit` column, so a
value of a component inside a component is counted once, for the inner one. A value behind a reference or a link is
another node's and is not read.
"""

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from jsonrag.leaf_table import Cell
from jsonrag.search_arguments import SearchRefused

TOP_GROUPS = 20  # the groups an answer lists, the ones with the most units
NUMBER_TYPES = ("integer", "number")


@dataclass(frozen=True)
class Percentile:
    """A value of the document, with its pointer, that the nearest-rank rule picks for the percentile."""

    percentile: int | float
    value: str | int | float
    pointer: str


@dataclass(frozen=True)
class Statistics:
    """What the values of a set of units add up to. `values` counts every scalar, `not_numbers` those that are no number,
    and `sum` and `mean` are over the numbers and absent when there is none."""

    values: int
    not_numbers: int
    sum: int | float | None
    mean: float | None
    percentiles: tuple[Percentile, ...]


@dataclass(frozen=True)
class Group:
    key: str
    units: int
    statistics: Statistics | None


@dataclass(frozen=True)
class Aggregation:
    """The units selected, their statistics when a value was asked, and with a group the TOP_GROUPS groups with the most
    units, the number of groups, the units left out and the units that have no value of the group's key. A unit is left
    out when it is in no listed group, and counts once however many unlisted groups it is in; a unit in a listed group
    and an unlisted one is shown. A unit with two group values is in both groups, so the groups' units can add up to
    more than `units`."""

    units: int
    statistics: Statistics | None
    groups: tuple[Group, ...] = ()
    group_count: int = 0
    units_left_out: int = 0
    units_without_group: int = 0


def summarise(
    read_values: Callable[[str], Sequence[Cell]],
    units: Sequence[str],
    value: str | None,
    group: str | None,
    percentiles: Sequence[int | float],
) -> Aggregation:
    """`read_values` gives the cells of a key in document order, their pointers and units in the form a call takes, and
    their ids in one order over all of them: ties between equal values go by it. Raises SearchRefused when a percentile
    is asked of a key that holds both numbers and strings in the units."""
    if not units:
        return Aggregation(0, None)
    selected = frozenset(units)
    cells: dict[str, list[Cell]] = defaultdict(list)
    for cell in read_values(value) if value is not None else ():
        if cell.unit in selected:
            cells[cell.unit].append(cell)
    numbers = sum(cell.json_type in NUMBER_TYPES for found in cells.values() for cell in found)
    strings = sum(cell.json_type == "string" for found in cells.values() for cell in found)
    if percentiles and numbers and strings:
        raise SearchRefused(
            f"percentiles: {value!r} holds {numbers} numbers and {strings} strings in the selected units; "
            "a percentile needs one kind"
        )

    def read_statistics(members: Iterable[str]) -> Statistics | None:
        return None if value is None else _write_statistics([c for unit in members for c in cells[unit]], percentiles)

    if group is None:
        return Aggregation(len(selected), read_statistics(units))
    owners: dict[str, dict[str, None]] = defaultdict(dict)  # each unit once under each value of the group key
    for cell in read_values(group):
        if cell.unit in selected:
            owners[cell.text][cell.unit] = None
    ranked = sorted(owners.items(), key=lambda item: (-len(item[1]), item[0]))
    listed = {unit for _, members in ranked[:TOP_GROUPS] for unit in members}
    grouped = {unit for members in owners.values() for unit in members}
    return Aggregation(
        len(selected),
        read_statistics(units),
        tuple(Group(name, len(members), read_statistics(members)) for name, members in ranked[:TOP_GROUPS]),
        len(ranked),
        len(grouped - listed),
        len(selected - grouped),
    )


def _write_statistics(cells: Sequence[Cell], percentiles: Sequence[int | float]) -> Statistics:
    numbers = [
        (cell.value, cell) for cell in cells if cell.json_type in NUMBER_TYPES and isinstance(cell.value, int | float)
    ]
    strings = [(cell.text, cell) for cell in cells if cell.json_type == "string"]
    total = sum(value for value, _ in numbers) if numbers else None
    # Both are never present when a percentile is asked: summarise refuses it.
    ranked = sorted(numbers or strings, key=lambda pair: (pair[0], pair[1].id))
    return Statistics(
        values=len(cells),
        not_numbers=len(cells) - len(numbers),
        sum=total,
        mean=None if total is None else total / len(numbers),
        percentiles=tuple(_pick(ranked, percentile) for percentile in percentiles) if ranked else (),
    )


def _pick(ranked: Sequence[tuple[str | int | float, Cell]], percentile: float) -> Percentile:
    """The nearest-rank percentile: the value at rank ceil(p / 100 * n), at least the first, ties in document order.
    Strings compare as text, which orders ISO 8601 dates in one offset."""
    value, cell = ranked[max(1, math.ceil(percentile * len(ranked) / 100)) - 1]
    return Percentile(percentile, value, cell.pointer)
