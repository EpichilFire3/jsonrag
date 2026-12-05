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
from jsonrag.moments import Unit
from jsonrag.search_arguments import SearchRefused

TOP_GROUPS = 20  # the groups an answer lists, the ones with the most units
NUMBER_TYPES = ("integer", "number")
_Ranked = tuple[str | int | float | None, str | int | float | None, Cell]  # order, the value shown, the cell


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
    group_by: Unit | None = None,
) -> Aggregation:
    """`read_values` gives the cells of a key in document order, their pointers and units in the form a call takes, and
    their ids in one order over all of them: ties between equal values go by it. With `group_by` the units are grouped
    by the day, month or year of the group key's dates, and a value coarser than that is in no group. Raises
    SearchRefused when a percentile is asked of a key that holds more than one of numbers, strings and dates in the
    units."""
    if not units:
        return Aggregation(0, None)
    selected = frozenset(units)
    cells: dict[str, list[Cell]] = defaultdict(list)
    for cell in read_values(value) if value is not None else ():
        if cell.unit in selected:
            cells[cell.unit].append(cell)
    kinds = {
        kind: len(found) for kind, found in _split_kinds([cell for found in cells.values() for cell in found]).items()
    }
    if percentiles and sum(bool(count) for count in kinds.values()) > 1:
        held = " and ".join(f"{count} {kind}" for kind, count in kinds.items() if count)
        raise SearchRefused(f"percentiles: {value!r} holds {held} in the selected units; a percentile needs one kind")

    def read_statistics(members: Iterable[str]) -> Statistics | None:
        return None if value is None else _write_statistics([c for unit in members for c in cells[unit]], percentiles)

    if group is None:
        return Aggregation(len(selected), read_statistics(units))
    owners: dict[str, dict[str, None]] = defaultdict(dict)  # each unit once under each value of the group key
    for cell in read_values(group):
        name = cell.text if group_by is None else cell.moment and cell.moment.write_group(group_by)
        if cell.unit in selected and name is not None:
            owners[name][cell.unit] = None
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


def _split_kinds(cells: Sequence[Cell]) -> dict[str, list[_Ranked]]:
    """The cells that are numbers, strings and dates, each as its order, the value shown and the cell. A text at a
    datetime place that is no date is in no kind."""
    return {
        "numbers": [
            (cell.value, cell.value, cell)
            for cell in cells
            if cell.json_type in NUMBER_TYPES and isinstance(cell.value, int | float)
        ],
        "strings": [
            (cell.text, cell.text, cell) for cell in cells if cell.json_type == "string" and cell.moment is None
        ],
        "dates": [
            (cell.moment.start, cell.text, cell) for cell in cells if cell.moment and cell.moment.start is not None
        ],
    }


def _write_statistics(cells: Sequence[Cell], percentiles: Sequence[int | float]) -> Statistics:
    kinds = _split_kinds(cells)
    numbers = kinds["numbers"]
    total = sum(value for value, _, _ in numbers) if numbers else None
    # Two kinds are never present when a percentile is asked: summarise refuses it.
    ranked = sorted(numbers or kinds["dates"] or kinds["strings"], key=lambda item: (item[0], item[2].id))
    return Statistics(
        values=len(cells),
        not_numbers=len(cells) - len(numbers),
        sum=total,
        mean=None if total is None else total / len(numbers),
        percentiles=tuple(_pick(ranked, percentile) for percentile in percentiles) if ranked else (),
    )


def _pick(ranked: Sequence[_Ranked], percentile: float) -> Percentile:
    """The nearest-rank percentile: the value at rank ceil(p / 100 * n), at least the first, ties in document order.
    Strings compare as text; dates by their instant, a period by its start, and are shown as written."""
    _, shown, cell = ranked[max(1, math.ceil(percentile * len(ranked) / 100)) - 1]
    return Percentile(percentile, shown, cell.pointer)
