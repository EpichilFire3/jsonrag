"""Check a parsed document against its metaschema and coerce what can be coerced, one error at a time.

Two coercions exist: a lossless conversion to the type the metaschema expects, and the omission of the keys it does
not allow. A pointer in a diagnostic or an error addresses the document as written: a coercion changes a value or
removes a key and never moves anything.
"""

import ast
import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, cast

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError, best_match, relevance
from jsonschema.protocols import Validator
from jsonschema.validators import validator_for
from pydantic import Field, JsonValue

from jsonrag import pointers
from jsonrag.adapter import Adapter
from jsonrag.contracts import Diagnostic
from jsonrag.document import Location, ParsedDocument, SourceFloat, SourceInt
from jsonrag.mapping import JSONPATH
from jsonrag.metaschema import MetaschemaError, bundled_registry, load_bundled


class DocumentRefused(ValueError):
    """The document is not an instance of the metaschema, or not of a version the class accepts. Nothing is built."""


class CoercionDiagnostic(Diagnostic):
    """A value converted, or a key omitted, to make a document an instance of its metaschema."""

    schema_version: str = "0.1.0"
    original: JsonValue = Field(description="The value as written.")
    coerced: JsonValue = Field(description='The value written in its place, or "omitted" for a key left out.')


CONTRACTS = (CoercionDiagnostic,)


@dataclass(frozen=True)
class _Change:
    path: Location
    original: JsonValue
    coerced: JsonValue
    is_omission: bool = False


@dataclass(frozen=True)
class _Check:
    """A validator and where in the document its instance sits: the whole document, or one component schema."""

    validator: Validator
    where: Location

    def errors(self, document: JsonValue) -> Iterator[ValidationError]:
        return self.validator.iter_errors(_at(document, self.where))


def _at(document: JsonValue, path: Location) -> Any:
    """The node at a path that was read from the document."""
    node: Any = document
    for token in path:
        node = node[token]
    return node


def _pointer(path: Location) -> str:
    return "".join(f"/{pointers.escape(str(token))}" for token in path)


def _validator(schema: dict[str, JsonValue]) -> Validator:
    return validator_for(schema, default=Draft202012Validator)(schema, registry=bundled_registry())


def _refusal(name: str, path: Location, message: str) -> DocumentRefused:
    return DocumentRefused(f"{name}#{_pointer(path)}: {message}")


def _read_text(found: object) -> str:
    """The text the author wrote: a string's value, or a number's source text."""
    text = found.text if isinstance(found, SourceInt | SourceFloat) else found
    return text if isinstance(text, str) else json.dumps(found)


def check_version(parsed: ParsedDocument, adapter: Adapter, class_name: str) -> None:
    """Raise DocumentRefused naming the declared and the accepted version. The pattern is matched against the text
    the author wrote: a string's value, or a number's source text."""
    version = adapter.mapping.version
    if version is None:
        return
    found = JSONPATH.findall(version.path, parsed.value)
    text = _read_text(found[0] if found else None)
    if found and adapter.accepts_version(text):
        return
    stated = f"declares the version {text}" if found else "states no version"
    raise DocumentRefused(
        f"{parsed.name}: {stated} at {version.path}, and {class_name} accepts only {version.accepts!r}"
    )


@dataclass(frozen=True)
class SkippedDocument:
    """A document of a set that the class does not recognise, with the text found where the mapping looks (None when
    that place holds nothing)."""

    name: str
    found: str | None


def find_skipped(parsed: ParsedDocument, adapter: Adapter) -> SkippedDocument | None:
    """None for a document the mapping recognises, which is every document when it states no recognition."""
    recognition = adapter.mapping.recognition
    if recognition is None:
        return None
    found = JSONPATH.findall(recognition.path, parsed.value)
    text = _read_text(found[0]) if found else None
    return None if text is not None and adapter.recognises(text) else SkippedDocument(parsed.name, text)


def _convert(value: object, expected: object, text: str | None = None) -> JsonValue:
    """The value as the type the metaschema expects, or None when no lossless conversion exists. A string is
    converted when its JSON reading writes back as the same text, so "12" is 12 and "012" or "True" is refused,
    and a reading is kept only if it is itself a type the metaschema expects ("12.5" is no integer). A number or
    boolean becomes the text the author wrote: `text` for a YAML boolean, which the value cannot carry."""
    wanted = expected if isinstance(expected, list) else [expected]
    if not isinstance(value, str):
        if not isinstance(value, bool | int | float) or "string" not in wanted:
            return None
        if isinstance(value, SourceInt | SourceFloat):
            return value.text
        return text if isinstance(value, bool) and text is not None else json.dumps(value)
    try:
        converted = json.loads(value)
    except ValueError:
        return None
    if isinstance(converted, bool):
        return converted if "boolean" in wanted and json.dumps(converted) == value else None
    reads_as = {"integer", "number"} if isinstance(converted, int) else {"number"}
    if isinstance(converted, int | float) and reads_as & set(wanted):
        return converted if math.isfinite(converted) and json.dumps(converted) == value else None
    return None


_UNEXPECTED = re.compile(r"(?:Additional|Unevaluated) properties are not allowed \((.*) (?:was|were) unexpected\)")
_UNMATCHED = re.compile(r"(.*) (?:does|do) not match any of the regexes: .*")


def _named_keys(error: ValidationError) -> dict[str, JsonValue] | None:
    """The keys a disallowed-key error names with their values; jsonschema gives the names only in its message."""
    found = _UNEXPECTED.fullmatch(error.message) or _UNMATCHED.fullmatch(error.message)
    instance = cast(dict[str, JsonValue], error.instance)
    try:
        keys = ast.literal_eval(f"({found.group(1)},)") if found else None
    except (ValueError, SyntaxError):
        return None
    is_named = isinstance(keys, tuple) and isinstance(instance, dict) and all(key in instance for key in keys)
    return {key: instance[key] for key in keys} if is_named and keys else None


def _underlying(error: ValidationError) -> list[ValidationError]:
    """The errors below a oneOf or anyOf that the validator ranks best, by best_match's own descent. best_match
    stops at a tie and returns the oneOf itself, so a tie is kept whole: 'true' under {oneOf: [object, object,
    boolean]} has three equal best errors, and only the last has a candidate."""
    if not error.context:
        return [error]
    lowest = relevance(min(error.context, key=relevance))
    return [leaf for each in error.context if relevance(each) == lowest for leaf in _underlying(each)]


def _leaves(error: ValidationError) -> list[ValidationError]:
    """Every error at the bottom of the error's context, in the validator's order."""
    return [leaf for each in error.context for leaf in _leaves(each)] if error.context else [error]


def _omissions(leaf: ValidationError, path: Location) -> list[_Change] | None:
    """The omission of the keys a disallowed-key error names, or None when it names no key or a `$ref` string: a
    reference is the one key that is never omitted."""
    is_disallowed = leaf.validator in ("additionalProperties", "unevaluatedProperties")
    keys = _named_keys(leaf) if is_disallowed and leaf.validator_value is False else None
    if not keys or isinstance(keys.get("$ref"), str):
        return None
    return [_Change((*path, key), value, "omitted", is_omission=True) for key, value in keys.items()]


def _candidate(
    error: ValidationError, where: Location, boolean_text: dict[Location, str]
) -> tuple[ValidationError, list[_Change]] | None:
    """The first of the error's best underlying errors that has a candidate coercion, with its changes. At a oneOf
    or anyOf error whose object holds a `$ref` string, the candidates are the omissions the branch that allows
    `$ref` calls for, wherever that branch ranks: a Swagger 2.0 response beside its `$ref` is not a response."""
    instance = cast(JsonValue, error.instance)
    if error.validator in ("oneOf", "anyOf") and isinstance(instance, dict) and isinstance(instance.get("$ref"), str):
        for leaf in _leaves(error):
            if leaf.absolute_path == error.absolute_path and (
                changes := _omissions(leaf, (*where, *leaf.absolute_path))
            ):
                return leaf, changes
        return None
    for leaf in _underlying(error):
        path = (*where, *leaf.absolute_path)
        instance = cast(JsonValue, leaf.instance)
        if (
            leaf.validator == "type"
            and (coerced := _convert(instance, leaf.validator_value, boolean_text.get(path))) is not None
        ):
            return leaf, [_Change(path, instance, coerced)]
        if changes := _omissions(leaf, path):
            return leaf, changes
    return None


def _apply(document: JsonValue, change: _Change) -> int:
    """Make the change. For an omitted key, the position it had in its object, which `_written` puts it back at."""
    parent = _at(document, change.path[:-1])
    if not change.is_omission:
        parent[change.path[-1]] = change.coerced
        return 0
    position = list(parent).index(change.path[-1])
    del parent[change.path[-1]]
    return position


def _copy(node: JsonValue) -> JsonValue:
    """The objects and arrays of the node copied; a scalar is shared (copy.deepcopy cannot copy a SourceInt)."""
    if isinstance(node, dict):
        return {key: _copy(value) for key, value in node.items()}
    return [_copy(item) for item in node] if isinstance(node, list) else node


def _written(document: JsonValue, path: Location, applied: list[tuple[_Change, int]]) -> JsonValue:
    """A copy of the node at the path as the author wrote it: the changes made below it undone, the last first."""
    node = _copy(_at(document, path))
    for change, position in reversed(applied):
        if change.path[: len(path)] != path or len(change.path) == len(path):
            continue
        parent = _at(node, change.path[len(path) : -1])
        if not change.is_omission:
            parent[change.path[-1]] = change.original
            continue
        members = list(parent.items())
        members.insert(position, (change.path[-1], change.original))
        parent.clear()
        parent.update(members)
    return node


def _diagnostic(name: str, change: _Change) -> CoercionDiagnostic:
    pointer = _pointer(change.path)
    if change.is_omission:
        message = f"the key {change.path[-1]!r} is not allowed by the metaschema and was omitted"
    else:
        message = (
            f"{json.dumps(change.original)} was converted to {json.dumps(change.coerced)}, as the metaschema expects"
        )
    return CoercionDiagnostic(
        code="coercion.omitted" if change.is_omission else "coercion.converted",
        severity="warning",
        document=name,
        pointer=pointer,
        message=message,
        original=change.original,
        coerced=change.coerced,
    )


def _checks(document: JsonValue, metaschema: dict[str, JsonValue], adapter: Adapter) -> list[_Check]:
    checks = [_Check(_validator(metaschema), ())]
    components = adapter.mapping.component_schemas
    if components is None or components.dialect is None:
        return checks
    dialect = load_bundled().get(components.dialect)
    if dialect is None:
        raise MetaschemaError(f"the component schema dialect {components.dialect!r} is not a bundled $id")
    validator = _validator(dialect)
    for path in components.paths:
        checks.extend(_Check(validator, match.parts) for match in JSONPATH.finditer(path, document))
    return checks


def validate(
    parsed: ParsedDocument, metaschema: dict[str, JsonValue], adapter: Adapter, strict: bool
) -> list[CoercionDiagnostic]:
    """Coerce the document in place and return one diagnostic per coercion, or raise DocumentRefused.

    The first remaining error is taken each time, in the validator's order, so one oneOf with three defects is
    coerced from its best underlying error three times. An error that is not coercible refuses the document. So does
    one whose location was already changed: its candidate did not remove it, and no combination of candidates is
    tried. A refusal at a changed location, or at a place around one, quotes the value as the author wrote it. The pass
    that finds no error is the whole-document validation of the coerced document.
    """
    document, name = parsed.value, parsed.name
    checks = _checks(document, metaschema, adapter)
    diagnostics: list[CoercionDiagnostic] = []
    changed: dict[Location, str] = {}  # each changed place with the message of the error its first change answered
    applied: list[tuple[_Change, int]] = []
    while found := next(((check, error) for check in checks for error in check.errors(document)), None):
        check, error = found
        candidate = _candidate(error, check.where, parsed.boolean_text)
        if candidate is None:
            reason = best_match([error])
            assert reason is not None
            path = (*check.where, *reason.absolute_path)
            message = changed.get(path, reason.message)
            if path not in changed and any(change.path[: len(path)] == path for change, _ in applied):
                # jsonschema writes the instance it refuses in its message, with the tried values in it
                message = message.replace(repr(reason.instance), repr(_written(document, path, applied)))
            raise _refusal(name, path, message)
        reason, changes = candidate
        if strict:
            raise _refusal(name, changes[0].path, reason.message)
        if (repeated := next((change.path for change in changes if change.path in changed), None)) is not None:
            raise _refusal(name, repeated, changed[repeated])
        for change in changes:
            applied.append((change, _apply(document, change)))
            changed[change.path] = reason.message
        diagnostics.extend(_diagnostic(name, change) for change in changes)
    return diagnostics
