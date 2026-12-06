"""The gold scripts of the final comparison's questions. A script reads the document and computes the gold answer and the
field pointers, or confirms that a key is absent or null; no model writes or checks a gold answer. A question whose script
cannot confirm its answer gets no gold, and the build drops it.
"""

import json
from collections.abc import Iterator
from typing import Annotated, Literal

from jsonpath_rfc9535 import JSONPathError, finditer
from pydantic import Field, JsonValue

from jsonrag.contracts import Frozen, Pointer
from jsonrag.pointers import escape, resolve

Operation = Literal["value", "list", "count", "absent", "null", "unit"]


class Place(Frozen):
    """A pointer into one document, named as the corpus names it (a path relative to the workload directory)."""

    document: str
    pointer: Pointer


class UnitGold(Frozen):
    """A find-the-unit question's gold: it arrives when any piece in the context covers a pointer at or under any of
    these, the rule earlier experiments scored by."""

    form: Literal["unit"] = "unit"
    places: tuple[Place, ...] = Field(min_length=1)


class FieldGold(Frozen):
    """Every gold field must arrive; `answer` is what the script read there."""

    form: Literal["field"] = "field"
    places: tuple[Place, ...] = Field(min_length=1)
    answer: JsonValue


class AbsenceGold(Frozen):
    """The key is nowhere in the document (`absent`), or is there and null wherever it is (`null`)."""

    form: Literal["absence"] = "absence"
    key: str
    state: Literal["absent", "null"]


class BenchmarkGold(Frozen):
    """FHIR-AgentBench's own answer, which no script recomputes; the only gold a script does not confirm."""

    form: Literal["benchmark"] = "benchmark"
    answer: str


Gold = Annotated[UnitGold | FieldGold | AbsenceGold | BenchmarkGold, Field(discriminator="form")]


class Recipe(Frozen):
    """What a writer proposes in place of an answer: JSONPaths and an operation. A join has one path per part of the
    document it asks about, and its gold answer holds each path's value in path order; `key` serves absent and null; `unit`
    has one path that selects the one object the question asks for."""

    op: Operation
    paths: tuple[str, ...] = ()
    key: str | None = None


def walk_entries(node: JsonValue) -> Iterator[tuple[str, JsonValue]]:
    """Every key and value of every object in the document."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key, value
            yield from walk_entries(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk_entries(item)


def confirm_absence(document: JsonValue, key: str, state: Literal["absent", "null"]) -> bool:
    """Over every key and value of the document: `absent` holds when no object has the key, `null` when some object has it
    and each one that does holds null."""
    values = [value for name, value in walk_entries(document) if name == key]
    return not values if state == "absent" else bool(values) and all(value is None for value in values)


def _select(document: JsonValue, path: str) -> list[tuple[str, JsonValue]] | None:
    """The pointer and value of every node the path selects, or None for a path that does not parse."""
    try:
        return [
            ("/" + "/".join(escape(str(part)) for part in node.location) if node.location else "", node.value)
            for node in finditer(path, document)
        ]
    except JSONPathError:
        return None


def _confirmed_answer(op: Operation, values: list[JsonValue]) -> JsonValue:
    """What one path's values give under the operation, or None when they are not a single scalar for `value` or not all
    scalars for `list`."""
    if op == "count":
        return len(values)
    if not all(isinstance(value, str | int | float | bool) for value in values):
        return None
    if op == "value":
        return values[0] if len(values) == 1 else None
    return sorted(values, key=json.dumps)


def compute_gold(document: JsonValue, name: str, recipe: Recipe) -> UnitGold | FieldGold | AbsenceGold | None:
    """The gold of a recipe over the document `name`, or None when the script cannot confirm it: a path that selects
    nothing, a value that is not a single scalar, a list of non-scalars, a key whose absence or null does not hold, a
    `unit` that is not one path selecting exactly one object. With more than one path every path must be confirmed, and
    the answer is the list of their answers in path order."""
    if recipe.op in ("absent", "null"):
        if recipe.key and confirm_absence(document, recipe.key, recipe.op):
            return AbsenceGold(key=recipe.key, state=recipe.op)
        return None
    selected = [_select(document, path) for path in recipe.paths]
    if recipe.op == "unit":
        if len(selected) != 1 or not selected[0] or len(selected[0]) != 1 or not isinstance(selected[0][0][1], dict):
            return None
        return UnitGold(places=(Place(document=name, pointer=selected[0][0][0]),))
    if not selected or any(not nodes for nodes in selected):
        return None
    answers = [_confirmed_answer(recipe.op, [value for _, value in nodes]) for nodes in selected]
    if any(answer is None for answer in answers):
        return None
    pointers = sorted({pointer for chosen in selected for pointer, _ in chosen})
    return FieldGold(
        places=tuple(Place(document=name, pointer=pointer) for pointer in pointers),
        answer=answers[0] if len(answers) == 1 else answers,
    )


def confirm_places(document: JsonValue, places: tuple[Place, ...]) -> list[JsonValue] | None:
    """The values at the places, or None when one names no node: a stored pointer the script cannot find is dropped."""
    try:
        return [resolve(document, place.pointer) for place in places]
    except LookupError:
        return None
