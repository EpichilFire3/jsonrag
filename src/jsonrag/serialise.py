"""The six serialisations of one JSON value; unquoted is the default and minified an option.

Unquoted is JSON structure with quotes left out where that is unambiguous (phase 0's compact notation). These writers
are copies of the experiment record's (p2_assembly.serialisations), which the product never imports.
"""

import io
import json
import re
from collections.abc import Callable, Iterator
from typing import Literal

from pydantic import JsonValue
from ruamel.yaml import YAML

from jsonrag.pointers import escape

Serialisation = Literal["pretty", "minified", "yaml", "ts-like", "flat-paths", "unquoted"]

_STRUCTURE = frozenset('{}[],:"\\\n\r\t')
_NUMBER = re.compile(r"-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?")
_COMMENT = re.compile(r"# [0-9]+ items")
_IDENTIFIER = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")


def write(value: JsonValue, serialisation: Serialisation = "unquoted") -> str:
    return _WRITERS[serialisation](value)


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
    structural character, a quote, a backslash, a newline or edge space, or reads as a number, true, false or null, or
    as a `# N items` comment. A list of two or more items opens with that comment and a newline."""
    if isinstance(value, dict):
        return "{" + ",".join(f"{_quote_unless_bare(key)}:{_write_unquoted(item)}" for key, item in value.items()) + "}"
    if isinstance(value, list):
        length = _count_items(value)
        comment = f"# {length} items\n" if length >= 2 else ""
        return "[" + comment + ",".join(_write_unquoted(item) for item in value) + "]"
    if isinstance(value, str):
        return _quote_unless_bare(value)
    return _write_minified(value)


def _count_items(items: list[JsonValue]) -> int:
    """The list's full length: a pruned tree ends a list it cut short with an `{"$elided": n}` item standing for n."""
    last = items[-1] if items else None
    if isinstance(last, dict) and len(last) == 1 and isinstance(elided := last.get("$elided"), int):
        return len(items) - 1 + elided
    return len(items)


def _quote_unless_bare(text: str) -> str:
    is_bare = (
        text == text.strip()
        and text != ""
        and not _COMMENT.fullmatch(text)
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


_WRITERS: dict[Serialisation, Callable[[JsonValue], str]] = {
    "pretty": _write_pretty,
    "minified": _write_minified,
    "yaml": _write_yaml,
    "ts-like": _write_ts_like,
    "flat-paths": _write_flat_paths,
    "unquoted": _write_unquoted,
}
