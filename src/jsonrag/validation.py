"""Check a parsed document against its metaschema, coerce what can be coerced and refuse with every failure left.

Two coercions exist: a lossless conversion to the type the metaschema expects, and the omission of the keys it does
not allow. A pointer in a diagnostic or an error addresses the document as written: a coercion changes a value or
removes a key and never moves anything. The failures left are grouped by place, value and message, each with the one
fix the product could apply (an omission, tried on a copy first); the caller approves fixes by passing them back.
"""

import ast
import json
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError, relevance
from jsonschema.protocols import Validator
from jsonschema.validators import validator_for
from pydantic import Field, JsonValue
from pydantic import ValidationError as ModelError

from jsonrag import pointers
from jsonrag.adapter import Adapter
from jsonrag.contracts import Diagnostic
from jsonrag.document import Location, ParsedDocument, SourceFloat, SourceInt
from jsonrag.failures import MAX_POINTERS, OMIT_ITEM, OMIT_KEY, Failure, Fix, FixRefused
from jsonrag.mapping import JSONPATH
from jsonrag.metaschema import MetaschemaError, check_downloaded, load_known, read_registry
from jsonrag.metaschema_validator import add_constant_forms
from jsonrag.places import make_place_reader


class DocumentRefused(ValueError):
    """The document is not an instance of the metaschema, or not of a version the class accepts. Nothing is built.
    For a document that breaks its metaschema, `failures` holds every failure left after the coercions."""

    def __init__(self, message: str, failures: Sequence[Failure] = ()) -> None:
        super().__init__(message)
        self.failures = tuple(failures)

    def to_json(self) -> str:
        return json.dumps(
            {"message": str(self), "failures": [failure.model_dump(mode="json") for failure in self.failures]}
        )


class CoercionDiagnostic(Diagnostic):
    """A value converted, or a key or list item omitted, to make a document an instance of its metaschema: by one of
    the two coercions, or by a fix the caller approved."""

    schema_version: str = "0.1.0"
    original: JsonValue = Field(description="The value as written.")
    coerced: JsonValue = Field(
        description='The value written in its place, or "omitted" for a key or list item left out.'
    )


CONTRACTS = (CoercionDiagnostic,)


@dataclass(frozen=True)
class _Change:
    path: Location
    original: JsonValue
    coerced: JsonValue
    is_omission: bool = False


@dataclass(frozen=True)
class _Check:
    """A validator, the reader of the places its errors are at, and where in the document its instance sits: the whole
    document, or one component schema."""

    validator: Validator
    read_place: Callable[[Iterable[object]], str]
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
    base = validator_for(schema, default=Draft202012Validator)
    return add_constant_forms(base)(schema, registry=read_registry(schema)[1])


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


def _collect_branch_errors(error: ValidationError) -> list[ValidationError]:
    """Every error of the branches `_underlying` takes its best errors from, nested alternatives resolved the same way.
    `_underlying` keeps the best errors only, and relevance puts the siblings of a best error behind it: the same
    failure at the other items of a list, or the other keys of the branch, which a refusal must still count."""
    if not error.context:
        return [error]
    lowest = relevance(min(error.context, key=relevance))
    chosen = {tuple(each.relative_schema_path)[:1] for each in error.context if relevance(each) == lowest}
    return [
        leaf
        for each in error.context
        if tuple(each.relative_schema_path)[:1] in chosen
        for leaf in _collect_branch_errors(each)
    ]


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


def _find_coercion(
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
    checks = [_Check(_validator(metaschema), make_place_reader(metaschema), ())]
    components = adapter.mapping.component_schemas
    if components is None or components.dialect is None:
        return checks
    dialect = load_known().get(components.dialect)
    if dialect is None:
        check_downloaded(components.dialect)
        raise MetaschemaError(f"the component schema dialect {components.dialect!r} is not a known $id")
    validator, read_place = _validator(dialect), make_place_reader(dialect)
    for path in components.paths:
        checks.extend(_Check(validator, read_place, match.location) for match in JSONPATH.finditer(path, document))
    return checks


# The keywords whose failure is about the value itself, the only ones a fix may answer by omitting it.
_VALUE_KEYWORDS = frozenset(
    [
        "enum",
        "const",
        "type",
        "pattern",
        "format",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
        "minLength",
        "maxLength",
    ]
)


@dataclass(frozen=True)
class _Occurrence:
    """One place in the document where a keyword fails, the alternatives of a oneOf or anyOf at that place merged."""

    path: Location
    place: str
    value: JsonValue
    keywords: tuple[str, ...]
    allowed: JsonValue
    message: str
    is_fixable: bool

    def to_key(self) -> tuple[str, str, str]:
        return self.place, json.dumps(self.value, default=str), self.message


def _write_message(leaf: ValidationError) -> str:
    """The error's message; a failed pattern also names the character that keeps the string from matching, the first
    one whose replacement by a letter makes it match (a no-break space is a space on the page and fails FHIR's `\\S`)."""
    text, pattern = leaf.instance, leaf.validator_value
    if leaf.validator != "pattern" or not isinstance(text, str) or not isinstance(pattern, str):
        return leaf.message
    for position, char in enumerate(text):
        if re.search(pattern, f"{text[:position]}a{text[position + 1 :]}"):
            name = unicodedata.name(char, "unnamed")
            return f"{leaf.message} (offending character {char!r}, U+{ord(char):04X} {name}, at position {position})"
    return leaf.message


def _merge(path: Location, place: str, leaves: list[ValidationError]) -> _Occurrence:
    keywords = tuple(dict.fromkeys(str(leaf.validator) for leaf in leaves))
    value = cast(JsonValue, leaves[0].instance)
    message = " or ".join(dict.fromkeys(_write_message(leaf) for leaf in leaves))
    allowed: JsonValue = None
    if set(keywords) <= {"enum", "const"}:
        allowed = []
        for leaf in leaves:
            for each in leaf.validator_value if leaf.validator == "enum" else [leaf.validator_value]:
                if each not in allowed:
                    allowed.append(each)
        if len(leaves) > 1:
            message = f"{value!r} is not one of {allowed!r}"
    elif len(keywords) == 1 and keywords[0] in _VALUE_KEYWORDS | {"required"}:
        allowed = cast(JsonValue, leaves[0].validator_value)
    return _Occurrence(path, place, value, keywords, allowed, message, bool(path) and set(keywords) <= _VALUE_KEYWORDS)


def _scan(document: JsonValue, checks: list[_Check]) -> list[tuple[_Check, ValidationError]]:
    return [(check, error) for check in checks for error in check.errors(document)]


def _collect_occurrences(errors: list[tuple[_Check, ValidationError]]) -> list[_Occurrence]:
    """Every failure the errors hold: those of each error's best branches, the best underlying errors first, those at
    one place merged."""
    found: dict[tuple[Location, str], list[ValidationError]] = {}
    for check, error in errors:
        best = _underlying(error)
        taken = {id(leaf) for leaf in best}
        for leaf in [*best, *(each for each in _collect_branch_errors(error) if id(each) not in taken)]:
            key = ((*check.where, *leaf.absolute_path), check.read_place(leaf.absolute_schema_path))
            found.setdefault(key, []).append(leaf)
    return [_merge(path, place, leaves) for (path, place), leaves in found.items()]


def _matches(occurrence: _Occurrence, fix: Fix) -> bool:
    if (
        not occurrence.is_fixable
        or occurrence.place != fix.place
        or occurrence.to_key()[1] != json.dumps(fix.value, default=str)
    ):
        return False
    last = occurrence.path[-1]
    return last == fix.key if fix.kind == OMIT_KEY else isinstance(last, int)


def _locate_original(path: Location, removed: dict[Location, list[int]]) -> Location:
    """The path as written, from the path now: each item that was removed before the index shifted it down."""
    original: Location = ()
    for token in path:
        if isinstance(token, int):
            index = token
            for gone in sorted(removed.get(original, ())):
                if gone <= index:
                    index += 1
            token = index
        original = (*original, token)
    return original


def _omit_all(
    document: JsonValue, checks: list[_Check], fix: Fix, removed: dict[Location, list[int]]
) -> list[tuple[Location, JsonValue]]:
    """Omit what the fix covers, with the path as written and the value of each, and add each removed item to
    `removed`, the document's. The metaschema shows some failures only once another is gone (Postman's items nest
    inside a oneOf), so it validates again until none is left."""
    done: list[tuple[Location, JsonValue]] = []
    while targets := sorted(
        {each.path for each in _collect_occurrences(_scan(document, checks)) if _matches(each, fix)}, reverse=True
    ):
        for path in targets:
            original = _locate_original(path, removed)
            done.append((original, _at(document, path)))
            del _at(document, path[:-1])[path[-1]]
            if isinstance(path[-1], int):
                removed.setdefault(original[:-1], []).append(original[-1])
    return sorted(done, key=lambda each: each[0])


def _propose(name: str, place: str, group: list[_Occurrence], touched: set[Location]) -> Fix | None:
    """The omission that answers the group, or None when a failure is no value's own, or a coercion changed its value."""
    if not all(each.is_fixable and each.path not in touched for each in group):
        return None
    lasts = {each.path[-1] for each in group}
    if all(isinstance(last, int) for last in lasts):
        return Fix(kind=OMIT_ITEM, document=name, place=place, value=group[0].value)
    if len(lasts) == 1 and isinstance(key := next(iter(lasts)), str):
        return Fix(kind=OMIT_KEY, document=name, place=place, key=key, value=group[0].value)
    return None


def _is_proposable(fix: Fix, document: JsonValue, checks: list[_Check], before: Counter[tuple[str, str, str]]) -> bool:
    """Whether omitting what the fix covers, in a copy, removes the failure and adds none."""
    copy = _copy(document)
    _omit_all(copy, checks, fix, {})
    after = Counter(each.to_key() for each in _collect_occurrences(_scan(copy, checks)))
    own = (fix.place, json.dumps(fix.value, default=str))
    return all(key[:2] != own and count <= before[key] for key, count in after.items())


def _recover_written(
    occurrence: _Occurrence,
    document: JsonValue,
    changed: dict[Location, str],
    touched: set[Location],
    applied: list[tuple[_Change, int]],
) -> tuple[JsonValue, str]:
    """The value of a failure and its message as the author's: at a coerced value, the message of the error the
    coercion answered; around one, the message with the value as written."""
    path = occurrence.path
    if path in changed:
        return next(change.original for change, _ in applied if change.path == path), changed[path]
    if path not in touched:
        return occurrence.value, occurrence.message
    value = _written(document, path, applied)
    # jsonschema writes the instance it refuses in its message, with the tried values in it
    return value, occurrence.message.replace(repr(occurrence.value), repr(value))


def _build_failures(
    name: str,
    document: JsonValue,
    checks: list[_Check],
    occurrences: list[_Occurrence],
    changed: dict[Location, str],
    applied: list[tuple[_Change, int]],
) -> list[Failure]:
    touched = {change.path[:length] for change, _ in applied for length in range(len(change.path) + 1)}
    groups: dict[tuple[str, str, str], tuple[list[_Occurrence], JsonValue]] = {}
    for occurrence in occurrences:
        value, message = _recover_written(occurrence, document, changed, touched, applied)
        key = (occurrence.place, json.dumps(value, default=str), message)
        groups.setdefault(key, ([], value))[0].append(occurrence)
    before = Counter(each.to_key() for each in occurrences)
    failures = []
    for (place, _, message), (group, value) in groups.items():
        fix = _propose(name, place, group, touched)
        failures.append(
            Failure(
                document=name,
                place=place,
                count=len(group),
                pointers=tuple(_pointer(each.path) for each in group[:MAX_POINTERS]),
                value=value,
                keywords=group[0].keywords,
                allowed=group[0].allowed,
                message=message,
                fix=fix if fix and _is_proposable(fix, document, checks, before) else None,
            )
        )
    return failures


def _describe(failures: list[Failure]) -> str:
    lines = []
    for failure in failures:
        line = f"{failure.document}#{failure.pointers[0]}: {failure.message}"
        if failure.count > 1:
            line += f" ({failure.count} occurrences: {', '.join(failure.pointers)})"
        lines.append(line + (f"; fix: {failure.fix.description}" if failure.fix else ""))
    if len(lines) == 1:
        return lines[0]
    return f"{failures[0].document} is not an instance of the metaschema, {len(lines)} failures:\n" + "\n".join(
        f"  - {line}" for line in lines
    )


def _read_fix(item: Fix | Mapping[str, JsonValue], names: Sequence[str], strict: bool) -> Fix:
    try:
        fix = item if isinstance(item, Fix) else Fix.model_validate(item)
    except ModelError as error:
        raise FixRefused(item, f"is not a fix: {error}") from error
    if strict:
        raise FixRefused(fix, "cannot be applied with strict=True, which coerces and fixes nothing")
    if fix.document not in names:
        built = f"the one built, {names[0]}" if len(names) == 1 else f"one of those built: {', '.join(names)}"
        raise FixRefused(fix, f"names a document that is not {built}")
    return fix


def read_fixes(
    fixes: Sequence[Fix | Mapping[str, JsonValue]], names: Sequence[str], strict: bool
) -> dict[str, list[Fix]]:
    """The approved fixes of a set, each under the document it names. Raises FixRefused for a fix that is not of the
    product's list, comes with `strict` or names a document the set did not build."""
    grouped: dict[str, list[Fix]] = {name: [] for name in names}
    for item in fixes:
        fix = _read_fix(item, names, strict)
        grouped[fix.document].append(fix)
    return grouped


def _diagnose(name: str, fix: Fix, original: Location, value: JsonValue) -> CoercionDiagnostic:
    return CoercionDiagnostic(
        code="fix.omitted_key" if fix.kind == OMIT_KEY else "fix.omitted_item",
        severity="warning",
        document=name,
        pointer=_pointer(original),
        message=f"{json.dumps(value, default=str)} at {fix.place} was omitted by the approved fix: {fix.description}",
        original=value,
        coerced="omitted",
    )


def _find_next_coercion(
    checks: list[_Check], document: JsonValue, boolean_text: dict[Location, str], changed: dict[Location, str]
) -> tuple[tuple[ValidationError, list[_Change]] | None, list[tuple[_Check, ValidationError]]]:
    """The first error, in the validator's order, with a coercion that does not touch a place already changed (a
    change that did not remove its error is not repeated), and the errors before it. With no coercion left, those
    are every error of the document."""
    left = []
    for check in checks:
        for error in check.errors(document):
            candidate = _find_coercion(error, check.where, boolean_text)
            if candidate and not any(change.path in changed for change in candidate[1]):
                return candidate, left
            left.append((check, error))
    return None, left


def validate(
    parsed: ParsedDocument,
    metaschema: dict[str, JsonValue],
    adapter: Adapter,
    strict: bool,
    fixes: Sequence[Fix | Mapping[str, JsonValue]] = (),
) -> list[CoercionDiagnostic]:
    """Coerce the document in place, apply the approved fixes and return one diagnostic per change, or raise
    DocumentRefused with every failure left. Raises FixRefused for a fix that is not of the product's list, names
    another document, comes with `strict` or matches no proposed fix of this document.

    The first coercible error is taken each time, in the validator's order, so one oneOf with three defects is
    coerced from its best underlying error three times. An error with no coercion, or one whose location was already
    changed (its candidate did not remove it, and no combination of candidates is tried), is left to be a failure. A
    failure at a changed location, or at a place around one, quotes the value as the author wrote it. `strict`
    coerces nothing. A fix is applied only if it is one of the fixes the refusal would propose.
    """
    document, name = parsed.value, parsed.name
    approved = [_read_fix(fix, [name], strict) for fix in fixes]
    checks = _checks(document, metaschema, adapter)
    diagnostics: list[CoercionDiagnostic] = []
    changed: dict[Location, str] = {}  # each changed place with the message of the error its first change answered
    applied: list[tuple[_Change, int]] = []
    left = _scan(document, checks) if strict else []
    while not strict:
        found, left = _find_next_coercion(checks, document, parsed.boolean_text, changed)
        if found is None:
            break
        reason, changes = found
        for change in changes:
            applied.append((change, _apply(document, change)))
            changed[change.path] = reason.message
        diagnostics.extend(_diagnostic(name, change) for change in changes)
    occurrences = _collect_occurrences(left)
    failures = _build_failures(name, document, checks, occurrences, changed, applied) if occurrences else []
    if approved:
        proposed = [failure.fix for failure in failures if failure.fix]
        if unmatched := next((fix for fix in approved if fix not in proposed), None):
            raise FixRefused(unmatched, f"matches nothing in {name}: no failure of the document has it as its fix")
        removed: dict[Location, list[int]] = {}
        for fix in approved:
            diagnostics.extend(
                _diagnose(name, fix, original, value) for original, value in _omit_all(document, checks, fix, removed)
            )
        occurrences = _collect_occurrences(_scan(document, checks))
        failures = _build_failures(name, document, checks, occurrences, changed, applied) if occurrences else []
    if failures:
        raise DocumentRefused(_describe(failures), failures)
    return diagnostics
