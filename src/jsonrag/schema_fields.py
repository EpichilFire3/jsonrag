"""The fields of a component schema that nothing else in the document uses, and which of them are units.

A field is a schema reached from the component schema's root, the root left out, through `properties`, `items` and
`additionalProperties`. Whatever else a field holds (a `$ref`, a composition branch) is part of it. A field that is no
unit belongs to the nearest unit around it, and so do its values.
"""

from collections.abc import Iterator
from typing import NamedTuple

from pydantic import JsonValue

from jsonrag.pointers import escape

Schema = dict[str, JsonValue]
SINGLES = {"items": "[]", "additionalProperties": "{}"}  # the key and the mark that stands for it in a path
TOP_LEVELS = 2  # an undescribed field this high is a unit when no field above it has a description


class _Field(NamedTuple):
    step: str  # the pointer from the schema to the field
    label: str  # a property's name, or the mark of items or additionalProperties
    schema: Schema
    is_property: bool


def _list_fields(schema: Schema) -> Iterator[_Field]:
    """The fields directly under a schema, properties first."""
    properties = schema.get("properties")
    for name, field in properties.items() if isinstance(properties, dict) else ():
        if isinstance(field, dict):
            yield _Field(f"/properties/{escape(name)}", name, field, is_property=True)
    for key, mark in SINGLES.items():
        if isinstance(field := schema.get(key), dict):
            yield _Field(f"/{key}", mark, field, is_property=False)


def list_field_units(root: JsonValue, pointer: str) -> dict[str, str]:
    """The pointer and the path of field names of each field that is a unit, in document order, for the component
    schema at the pointer. A field is a unit when it has a description; when no field above it and none below it has
    one; or when it is a property in the first two levels and no field above it has one."""
    if not isinstance(root, dict):
        return {}
    holds: dict[int, bool] = {}  # by node: whether it or a field below it has a description

    def is_described_below(schema: Schema) -> bool:
        if id(schema) not in holds:
            holds[id(schema)] = bool(schema.get("description")) or any(
                is_described_below(field.schema) for field in _list_fields(schema)
            )
        return holds[id(schema)]

    units: dict[str, str] = {}

    def walk(parent: Schema, place: str, path: str, level: int, is_owned: bool) -> None:
        """`is_owned` is True when a field above has a description: it is the unit that holds this one."""
        for field in _list_fields(parent):
            own = f"{place}{field.step}"
            where = f"{path}.{field.label}" if field.is_property and path else f"{path}{field.label}"
            depth = level + field.is_property
            described = bool(field.schema.get("description"))
            if (
                described
                or not is_owned
                and (field.is_property and depth <= TOP_LEVELS or not is_described_below(field.schema))
            ):
                units[own] = where
            walk(field.schema, own, where, depth, is_owned or described)

    walk(root, pointer, "", 0, False)
    return units


def shallow(schema: Schema) -> Schema:
    """A field's own keywords and the names of its children, without their subtrees."""
    own = {
        key: value
        for key, value in schema.items()
        if key != "properties" and not (key in SINGLES and isinstance(value, dict))
    }
    children: list[JsonValue] = [field.label for field in _list_fields(schema)]
    return {**own, "children": children} if children else own
