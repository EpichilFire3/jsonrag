"""The card's six serialisations (T) of one JSON value, each with the check that its text reads back to the value.

Unquoted is phase 0's compact notation, ported from its harness (experiments/phase_0/P0-llm-screen/harness/render.py),
which is a record and not importable. Its assertions became ValueError, so a malformed text fails the same way under
python -O."""

import io
import json
import re
from collections.abc import Callable, Iterator
from typing import Literal, get_args

from pydantic import JsonValue
from ruamel.yaml import YAML, YAMLError

from jsonrag.pointers import escape

Serialisation = Literal["pretty", "minified", "yaml", "ts-like", "flat-paths", "unquoted"]
SERIALISATIONS: tuple[Serialisation, ...] = get_args(Serialisation)

_STRUCTURE = frozenset('{}[],:"\\\n\r\t')
_NUMBER = re.compile(r"-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?")
_IDENTIFIER = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")


def write(value: JsonValue, serialisation: Serialisation) -> str:
    return _WRITERS[serialisation](value)


def is_round_trip(text: str, value: JsonValue, serialisation: Serialisation) -> bool:
    """Whether text, read back, is value. Flat-paths is held to the card's test for it, the same set of (pointer,
    value) pairs; every other serialisation must read back to the same JSON, and a malformed text fails."""
    try:
        if serialisation == "flat-paths":
            pairs = (line.partition(": ") for line in text.split("\n"))
            return {(pointer, _dump(json.loads(leaf))) for pointer, _, leaf in pairs} == {
                (pointer, _dump(leaf)) for pointer, leaf in _walk_leaves(value, "")
            }
        return _dump(_READERS[serialisation](text)) == _dump(value)
    except (ValueError, YAMLError):
        return False


def _dump(value: JsonValue) -> str:
    """Canonical JSON, members sorted. Python's == would equal True and 1, and 1 and 1.0."""
    return json.dumps(value, sort_keys=True)


def _write_pretty(value: JsonValue) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)


def _write_minified(value: JsonValue) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def _write_yaml(value: JsonValue) -> str:
    # ruamel's default is YAML 1.2; setting the version would add a `%YAML 1.2` directive line to every render.
    yaml = YAML(typ="safe")
    yaml.default_flow_style = False
    yaml.allow_unicode = True
    yaml.sort_base_mapping_type_on_output = False  # the default sorts; the other five keep member order
    yaml.width = 2**31 - 1  # the default folds a long description over lines, which costs tokens and reads worse
    out = io.StringIO()
    # A document read from YAML holds the loader's CommentedMaps, which the safe dumper refuses, and keeps an alias as
    # one shared container, which it would write as an &id001 anchor. A fresh plain copy has neither.
    yaml.dump(json.loads(_write_minified(value)), out)
    return out.getvalue()


def _read_yaml(text: str) -> JsonValue:
    return YAML(typ="safe").load(text)


def _write_ts_like(value: JsonValue, indent: str = "") -> str:
    """An object literal as TypeScript writes one: a member per line, a key bare when it is an identifier."""
    inner = indent + "  "
    if isinstance(value, dict) and value:
        members = (
            f"{inner}{key if _IDENTIFIER.fullmatch(key) else json.dumps(key, ensure_ascii=False)}: "
            f"{_write_ts_like(item, inner)}"
            for key, item in value.items()
        )
        return "{\n" + ",\n".join(members) + f"\n{indent}}}"
    if isinstance(value, list) and value:
        return "[\n" + ",\n".join(f"{inner}{_write_ts_like(item, inner)}" for item in value) + f"\n{indent}]"
    return _write_minified(value)


def _write_flat_paths(value: JsonValue) -> str:
    """One `pointer: value` line per leaf, the value as JSON so a string holding a newline stays on its line."""
    return "\n".join(f"{pointer}: {_write_minified(leaf)}" for pointer, leaf in _walk_leaves(value, ""))


def _write_unquoted(value: JsonValue) -> str:
    """JSON structure with the quotes left out where that is unambiguous: a key or string is bare unless it holds a
    structural character, a quote, a backslash, a newline or edge space, or reads as a number, true, false or null."""
    if isinstance(value, dict):
        return "{" + ",".join(f"{_quote_unless_bare(key)}:{_write_unquoted(item)}" for key, item in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(_write_unquoted(item) for item in value) + "]"
    if isinstance(value, str):
        return _quote_unless_bare(value)
    return _write_minified(value)


def _quote_unless_bare(text: str) -> str:
    is_bare = (
        text == text.strip()
        and text != ""
        and not _STRUCTURE.intersection(text)
        and text not in ("true", "false", "null")
        and not _NUMBER.fullmatch(text)
    )
    return text if is_bare else json.dumps(text, ensure_ascii=False)


def _walk_leaves(value: JsonValue, pointer: str) -> Iterator[tuple[str, JsonValue]]:
    if isinstance(value, dict) and value:
        for key, item in value.items():
            yield from _walk_leaves(item, f"{pointer}/{escape(key)}")
    elif isinstance(value, list) and value:
        for index, item in enumerate(value):
            yield from _walk_leaves(item, f"{pointer}/{index}")
    else:
        yield pointer, value


class _Reader:
    """Reads JSON-like text. Under the ts-like notation blanks between tokens are skipped and a bare key must be an
    identifier; under unquoted both keys and strings run to the next structural character and blanks are content."""

    def __init__(self, text: str, is_unquoted: bool) -> None:
        self.text = text
        self.is_unquoted = is_unquoted
        self.position = 0

    def read(self) -> JsonValue:
        value = self.read_value()
        self.skip()
        if self.position != len(self.text):
            raise ValueError(f"trailing data at {self.position}")
        return value

    def skip(self) -> None:
        while not self.is_unquoted and self.position < len(self.text) and self.text[self.position] in " \n":
            self.position += 1

    def peek(self) -> str:
        self.skip()
        return self.text[self.position] if self.position < len(self.text) else ""

    def take(self, expected: str) -> None:
        if self.peek() != expected:
            raise ValueError(f"expected {expected!r} at {self.position}")
        self.position += 1

    def read_quoted(self) -> str:
        value, self.position = json.JSONDecoder().raw_decode(self.text, self.position)
        return value

    def read_word(self) -> str:
        start = self.position
        while self.position < len(self.text) and self.text[self.position] not in "{}[],:":
            self.position += 1
        return self.text[start : self.position]

    def read_key(self) -> str:
        if self.peek() == '"':
            return self.read_quoted()
        word = self.read_word()
        if not self.is_unquoted and not _IDENTIFIER.fullmatch(word):
            raise ValueError(f"bare key {word!r} at {self.position}")
        return word

    def read_scalar(self) -> JsonValue:
        if self.peek() == '"':
            return self.read_quoted()
        if not self.is_unquoted:
            value, self.position = json.JSONDecoder().raw_decode(self.text, self.position)
            return value
        word = self.read_word()
        return json.loads(word) if word in ("true", "false", "null") or _NUMBER.fullmatch(word) else word

    def read_members(self, close: str, read_member: Callable[[], None]) -> None:
        if self.peek() == close:
            self.position += 1
            return
        while True:
            read_member()
            char = self.peek()
            self.position += 1
            if char == close:
                return
            if char != ",":
                raise ValueError(f"expected ',' or {close!r} at {self.position - 1}")

    def read_value(self) -> JsonValue:
        char = self.peek()
        if char == "{":
            self.position += 1
            mapping: dict[str, JsonValue] = {}

            def read_pair() -> None:
                key = self.read_key()
                self.take(":")
                mapping[key] = self.read_value()

            self.read_members("}", read_pair)
            return mapping
        if char == "[":
            self.position += 1
            items: list[JsonValue] = []
            self.read_members("]", lambda: items.append(self.read_value()))
            return items
        return self.read_scalar()


_WRITERS: dict[Serialisation, Callable[[JsonValue], str]] = {
    "pretty": _write_pretty,
    "minified": _write_minified,
    "yaml": _write_yaml,
    "ts-like": _write_ts_like,
    "flat-paths": _write_flat_paths,
    "unquoted": _write_unquoted,
}
_READERS: dict[Serialisation, Callable[[str], JsonValue]] = {
    "pretty": json.loads,
    "minified": json.loads,
    "yaml": _read_yaml,
    "ts-like": lambda text: _Reader(text, is_unquoted=False).read(),
    "unquoted": lambda text: _Reader(text, is_unquoted=True).read(),
}
