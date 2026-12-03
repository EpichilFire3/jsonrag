"""The metaschema validator: jsonschema's, with two additions that change no verdict.

A oneOf or anyOf whose branches all fix one key to a constant (`properties.resourceType.const`) is checked against the
branches the instance's constant names: every other branch fails on that key, so the verdict is the full check's, at
the cost of one branch where a FHIR Bundle's entries would cost a hundred and fifty. And a `$ref` leaves a marker in
the error's schema path, which `read_place` reads to name the place a failure is at.
"""

import json
from collections.abc import Iterable
from functools import cache
from typing import Any
from urllib.parse import urldefrag, urlsplit

from attrs import fields
from jsonschema import validators
from jsonschema.exceptions import ValidationError
from jsonschema.protocols import Validator
from jsonschema.validators import validator_for

_MAX_REF_CHAIN = 16


class Via(str):
    """The `$ref` a schema path went through, which jsonschema leaves out of the path."""


def _name_definition(reference: str) -> str:
    """The name a reference gives its target: the last token of its fragment, else its file's name."""
    url, fragment = urldefrag(reference)
    if fragment:
        return fragment.rsplit("/", 1)[-1]
    return urlsplit(url).path.rsplit("/", 1)[-1] or "$"


def read_place(schema_path: Iterable[object]) -> str:
    """`<owner>.<key>` for the place a keyword of the schema path applies to: the owner is the definition entered by
    the last `$ref` (`$` from the root) and the keys are the properties named since."""
    owner, keys, is_naming = "$", [], False
    for token in schema_path:
        if isinstance(token, Via):
            owner, keys, is_naming = _name_definition(token), [], False
        elif is_naming:
            keys.append(str(token))
            is_naming = False
        elif token in ("properties", "patternProperties"):
            is_naming = True
    return ".".join([owner, *keys])


def _read_constants(validator: Any, branch: object) -> dict[str, str] | None:
    """The key of each property the branch (a reference followed) fixes to a scalar, with the constant as JSON text."""
    for _ in range(_MAX_REF_CHAIN):
        if not isinstance(branch, dict) or "$ref" not in branch:
            break
        branch = validator._resolver.lookup(branch["$ref"]).contents
    properties = branch.get("properties") if isinstance(branch, dict) else None
    if not isinstance(properties, dict):
        return None
    return {
        key: json.dumps(each["const"])
        for key, each in properties.items()
        if isinstance(each, dict)
        and "const" in each
        and isinstance(each["const"], str | int | float | bool | type(None))
    }


def _read_table(validator: Any, branches: list[object]) -> tuple[str, dict[str, list[int]]] | None:
    """The key every branch fixes, and for each constant the branches that fix it to that constant."""
    fixed = [_read_constants(validator, branch) for branch in branches]
    if len(branches) < 2 or any(each is None for each in fixed):
        return None
    common = set.intersection(*(set(each) for each in fixed if each is not None))
    key = next((key for key in fixed[0] or () if key in common), None)
    if key is None:
        return None
    table: dict[str, list[int]] = {}
    for index, each in enumerate(fixed):
        table.setdefault(each[key] if each else "", []).append(index)
    return key, table


_EXTENDED: set[type] = set()
# Each branch list by id, the list kept beside its table so that its id is never reused.
_TABLES: dict[int, tuple[list[object], tuple[str, dict[str, list[int]]] | None]] = {}


def _find_branches(validator: Any, branches: list[object], instance: object) -> list[int] | None:
    """The branches the instance's constant names, or None when it names none or the branches are not told apart."""
    if not isinstance(instance, dict):
        return None
    cached = _TABLES.get(id(branches))
    if cached is None:
        cached = _TABLES[id(branches)] = (branches, _read_table(validator, branches))
    if cached[1] is None:
        return None
    key, table = cached[1]
    value = instance.get(key)
    if key not in instance or not isinstance(value, str | int | float | bool | type(None)):
        return None
    return table.get(json.dumps(value))


@cache
def add_constant_forms(base: type[Validator]) -> type[Validator]:
    one_of, any_of, ref = (base.VALIDATORS.get(name) for name in ("oneOf", "anyOf", "$ref"))

    def check_one_of(
        validator: Any, branches: list[object], instance: object, schema: object
    ) -> Iterable[ValidationError]:
        named = _find_branches(validator, branches, instance)
        if named is None:
            yield from one_of(validator, branches, instance, schema)
            return
        failed: list[ValidationError] = []
        valid = []
        for index in named:
            errors = list(validator.descend(instance, branches[index], schema_path=index))
            if errors:
                failed.extend(errors)
            else:
                valid.append(branches[index])
        if not valid:
            yield ValidationError(f"{instance!r} is not valid under any of the given schemas", context=failed)
        elif len(valid) > 1:
            yield ValidationError(f"{instance!r} is valid under each of {', '.join(repr(each) for each in valid)}")

    def check_any_of(
        validator: Any, branches: list[object], instance: object, schema: object
    ) -> Iterable[ValidationError]:
        named = _find_branches(validator, branches, instance)
        if named is None:
            yield from any_of(validator, branches, instance, schema)
            return
        failed: list[ValidationError] = []
        for index in named:
            errors = list(validator.descend(instance, branches[index], schema_path=index))
            if not errors:
                return
            failed.extend(errors)
        yield ValidationError(f"{instance!r} is not valid under any of the given schemas", context=failed)

    def mark_ref(validator: Any, target: str, instance: object, schema: object) -> Iterable[ValidationError]:
        for error in ref(validator, target, instance, schema):
            error.schema_path.appendleft(Via(target))
            yield error

    extended = validators.extend(base, {"oneOf": check_one_of, "anyOf": check_any_of, "$ref": mark_ref})

    def evolve(self: Any, **changes: Any) -> Validator:
        """jsonschema's evolve, which hands a subschema that states its own `$schema` to the plain class of that
        dialect: Postman's definitions each state theirs, and the extensions would stop at the first reference."""
        changes.setdefault("schema", self.schema)
        chosen = validator_for(changes["schema"], default=type(self))
        chosen = chosen if chosen in _EXTENDED else add_constant_forms(chosen)
        for field in fields(type(self)):
            if field.init and field.alias not in changes:
                changes[field.alias] = getattr(self, field.name)
        return chosen(**changes)

    extended.evolve = evolve  # pyright: ignore[reportAttributeAccessIssue] - as jsonschema does
    _EXTENDED.add(extended)
    return extended
