"""Parse a document file into JSON values under caps on bytes, nesting depth and YAML alias expansions.

JSON goes through the standard library and carries no source positions. YAML is read as YAML 1.2 in
ruamel's round-trip mode, so every mapping and sequence keeps the line and column of its nodes.
"""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

from pydantic import JsonValue
from ruamel.yaml import YAML, YAMLError
from ruamel.yaml.comments import CommentedBase, CommentedMap
from ruamel.yaml.constructor import RoundTripConstructor
from ruamel.yaml.scalarbool import ScalarBoolean

from jsonrag.contracts import Position, UnitGraph
from jsonrag.pointers import escape


@dataclass(frozen=True)
class Caps:
    """Safety stops against hostile input, not document defects. bytes, depth and units default to four
    times the largest value in W-BIG; aliases is a fixed count because no corpus YAML file uses an alias
    (counted 2026-11-09), so a corpus-derived default would be zero."""

    bytes: int = 56_826_552  # GitHub's 14,206,638
    depth: int = 104  # Stripe's 26 nested containers
    units: int = 13_524  # GitHub's 3,381 units
    aliases: int = 10_000


DEFAULT_CAPS = Caps()


class LoadError(Exception):
    """The document cannot be parsed into JSON values. No unit graph is produced for it."""

    def __init__(self, document: str, reason: str) -> None:
        super().__init__(f"{document}: {reason}")
        self.document = document


class CapError(LoadError):
    def __init__(self, document: str, cap: str, limit: int) -> None:
        super().__init__(document, f"exceeds the {cap} cap of {limit}")
        self.cap = cap
        self.limit = limit


@dataclass(frozen=True)
class Source:
    uri: str
    sha256: str
    document: JsonValue


class _Constructor(RoundTripConstructor):
    """YAML 1.2's core schema has no timestamp, and JSON no date: a date stays the text it was written as."""


_Constructor.add_constructor("tag:yaml.org,2002:timestamp", _Constructor.construct_yaml_str)


def load(path: Path, caps: Caps = DEFAULT_CAPS) -> Source:
    """Raises LoadError for input that cannot be parsed and CapError for input past a cap."""
    uri = path.resolve().as_uri()
    with path.open("rb") as file:
        raw = file.read(caps.bytes + 1)
    if len(raw) > caps.bytes:
        raise CapError(uri, "bytes", caps.bytes)
    yaml = YAML(typ="rt")
    yaml.Constructor = _Constructor
    try:
        document = json.loads(raw) if path.suffix == ".json" else yaml.load(raw)
    except (ValueError, YAMLError) as error:
        raise LoadError(uri, f"cannot be parsed: {error}") from error
    except RecursionError as error:
        # The parsers recurse once per nesting level, so input this deep never reaches the depth walk.
        raise CapError(uri, "depth", caps.depth) from error
    return Source(uri, hashlib.sha256(raw).hexdigest(), _settle(document, uri, caps))


def reattach(graph: UnitGraph, caps: Caps = DEFAULT_CAPS) -> None:
    """Re-attach a graph read back from disk to its source, loaded from its URI. Refused, naming both
    digests, when the document there has changed."""
    source = load(Path(url2pathname(urlparse(graph.document).path)), caps)
    graph.attach(source.document, source.sha256)


def locate(container: JsonValue, key: str | None = None) -> Position | None:
    """The 1-based line and column of container[key], or of the container itself when key is None.
    None for a JSON document, whose parser records no positions."""
    if not isinstance(container, CommentedBase):
        return None
    if key is None:
        line, column = container.lc.line, container.lc.col
    else:
        line, column = container.lc.value(key)
    return Position(line=line + 1, column=column + 1)


def _coerce_scalar(value: object, uri: str, pointer: str) -> JsonValue:
    """ruamel keeps source formatting in scalar subclasses; a JSON value has no room for it."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, ScalarBoolean):
        return bool(value)
    if isinstance(value, str):
        return str(value)
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value)
    raise LoadError(uri, f"{pointer or '/'} holds a {type(value).__name__}, which has no JSON form")


def _settle(document: object, uri: str, caps: Caps) -> JsonValue:
    """Check the depth and alias caps, and make every key a string and every scalar a plain JSON value.
    Done in place, so the containers keep their line and column."""
    seen: set[int] = set()
    expansions = 0

    def visit(node: object, depth: int, pointer: str) -> JsonValue:
        nonlocal expansions
        if not isinstance(node, dict | list):
            return _coerce_scalar(node, uri, pointer)
        if depth > caps.depth:
            raise CapError(uri, "depth", caps.depth)
        # A container met twice is an alias; walking it again is the expansion a reader of the
        # document performs, so the count grows as fast as the expanded document does.
        if id(node) in seen:
            expansions += 1
            if expansions > caps.aliases:
                raise CapError(uri, "aliases", caps.aliases)
        seen.add(id(node))
        if isinstance(node, list):
            for index, item in enumerate(node):
                node[index] = visit(item, depth + 1, f"{pointer}/{index}")
            return node
        if isinstance(node, CommentedMap) and not all(isinstance(key, str) for key in node):
            _stringify_keys(node, uri, pointer)
        for key, item in list(node.items()):
            node[key] = visit(item, depth + 1, f"{pointer}/{escape(key)}")
        return node

    return visit(document, 1, "")


def _stringify_keys(mapping: CommentedMap, uri: str, pointer: str) -> None:
    """YAML reads `200:` as an integer key; JSON Pointer tokens are strings, so it becomes "200"."""
    items = list(mapping.items())
    marks = dict(mapping.lc.data)
    mapping.clear()
    for key, item in items:
        text = key if isinstance(key, str) else json.dumps(_coerce_scalar(key, uri, pointer))
        mapping[text] = item
        if key in marks:
            mapping.lc.data[text] = marks[key]
