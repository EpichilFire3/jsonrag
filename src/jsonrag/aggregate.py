"""Aggregation: counts, sum, mean and nearest-rank percentiles of the values of a key over a selection of units, grouped
by the values of another key.

A value belongs to the innermost unit around it, which is the unit the leaf table writes in its `unit` column, so a
value of a component inside a component is counted once, for the inner one. A value behind a reference or a link is
another node's and is not read.
"""

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from jsonrag.leaf_table import Cell, LeafTable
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
    units, the number of groups, the units that are in groups not listed and the units that have no value of the group's
    key. A unit with two group values is in both groups, so the groups' units can add up to more than `units`."""

    units: int
    statistics: Statistics | None
    groups: tuple[Group, ...] = ()
    group_count: int = 0
    units_left_out: int = 0
    units_without_group: int = 0


def summarise(
    table: LeafTable, units: Sequence[str], value: str | None, group: str | None, percentiles: Sequence[int | float]
) -> Aggregation:
    """Raises SearchRefused when a percentile is asked of a key that holds both numbers and strings in the units."""
    if not units:
        return Aggregation(0, None)
    selected = frozenset(units)
    cells: dict[str, list[Cell]] = defaultdict(list)
    for cell in table.read_values(value) if value is not None else ():
        if cell.unit in selected:
            cells[cell.unit].append(cell)
    numbers = sum(cell.json_type in NUMBER_TYPES for found in cells.values() for cell in found)
    strings = sum(cell.json_type == "string" for found in cells.values() for cell in found)
    if percentiles and numbers and strings:
        raise SearchRefused(
            f"percentiles: {value!r} holds {numbers} numbers and {strings} strings in the selected units; "
            "a percentile needs one kind"
        )

    def summary(members: Sequence[str]) -> Statistics | None:
        return None if value is None else _write_statistics([c for unit in members for c in cells[unit]], percentiles)

    if group is None:
        return Aggregation(len(selected), summary(units))
    owners = _list_owners(table.read_values(group), selected)
    ranked = sorted(owners.items(), key=lambda item: (-len(item[1]), item[0]))
    grouped = {unit for members in owners.values() for unit in members}
    return Aggregation(
        len(selected),
        summary(units),
        tuple(Group(name, len(members), summary(members)) for name, members in ranked[:TOP_GROUPS]),
        len(ranked),
        sum(len(members) for _, members in ranked[TOP_GROUPS:]),
        len(selected - grouped),
    )


def _list_owners(cells: Sequence[Cell], selected: frozenset[str]) -> dict[str, list[str]]:
    """The selected units under each value of a key, each unit once per value."""
    found: dict[str, dict[str, None]] = defaultdict(dict)
    for cell in cells:
        if cell.unit in selected:
            found[cell.text][cell.unit] = None
    return {name: list(members) for name, members in found.items()}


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
