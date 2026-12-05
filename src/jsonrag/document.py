"""Parse the document a retriever is built from: a file, or the author's own text.

The loader (loader.py) belongs to the legacy tier and turns every number into a plain one, but coercion needs the
text the author wrote (a YAML `version: 1.0` is the string "1.0"), so a number or boolean here keeps it.
"""

import base64
import hashlib
import json
import mmap
import re
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

from pydantic import JsonValue
from ruamel.yaml import YAML, YAMLError
from ruamel.yaml.comments import TaggedScalar
from ruamel.yaml.constructor import RoundTripConstructor
from ruamel.yaml.nodes import Node, ScalarNode
from ruamel.yaml.scalarbool import ScalarBoolean

from jsonrag import loader
from jsonrag.loader import CapError, LoadError, NonJsonText
from jsonrag.mapping import JSONPATH, Mapping

# A stream is read whole before its documents are parsed, so its total is bounded as well as each document.
STREAM_BYTES_FACTOR = 4

_ACCEPTED = "a path object that names a JSON or YAML file, or the document's own text as str or bytes"


class SourceInt(int):
    text: str

    def __new__(cls, value: int, text: str) -> Self:
        kept = super().__new__(cls, value)
        kept.text = text
        return kept


class SourceFloat(float):
    text: str

    def __new__(cls, value: float, text: str) -> Self:
        kept = super().__new__(cls, value)
        kept.text = text
        return kept


@dataclass(frozen=True)
class SourceBool:
    """A YAML boolean as read, with the text the author wrote (`True`); Python's bool cannot carry it."""

    value: bool
    text: str = field(compare=False)


Location = tuple[str | int, ...]


@dataclass(frozen=True)
class ParsedDocument:
    name: str  # the file's name for a path and "document" for text: what unit ids and diagnostics carry
    value: JsonValue
    boolean_text: dict[Location, str]  # the author's text of each YAML boolean, by where it sits in value
    sha256: str  # of the source's bytes, which a unit graph records


class _Constructor(RoundTripConstructor):
    """YAML 1.2's core schema has no timestamp, and JSON no date: a date stays the text it was written as. Each
    document's span in the text is kept, from its first token to its last, with the text, which the reader clears when
    the stream ends."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.spans: list[tuple[int, int]] = []
        self.text = ""

    def construct_document(self, node: Node) -> Any:
        self.text = self.loader.reader.buffer
        self.spans.append((node.start_mark.index, node.end_mark.index))
        return super().construct_document(node)

    def construct_source_int(self, node: ScalarNode) -> SourceInt:
        return SourceInt(int(super().construct_yaml_int(node)), node.value)

    def construct_source_float(self, node: ScalarNode) -> SourceFloat:
        return SourceFloat(float(super().construct_yaml_float(node)), node.value)

    def construct_source_bool(self, node: ScalarNode) -> SourceBool:
        return SourceBool(super().construct_yaml_bool(node), node.value)


_Constructor.add_constructor("tag:yaml.org,2002:timestamp", _Constructor.construct_yaml_str)
_Constructor.add_constructor("tag:yaml.org,2002:int", _Constructor.construct_source_int)
_Constructor.add_constructor("tag:yaml.org,2002:float", _Constructor.construct_source_float)
_Constructor.add_constructor("tag:yaml.org,2002:bool", _Constructor.construct_source_bool)


def _scalar(value: object) -> JsonValue:
    """ruamel keeps source formatting in scalar subclasses; a JSON value has no room for it."""
    if value is None or isinstance(value, bool | float | SourceInt | NonJsonText):
        return value
    if isinstance(value, SourceBool):
        return value.value
    if isinstance(value, ScalarBoolean):
        return bool(value)
    if isinstance(value, str):
        return str(value)
    if isinstance(value, bytes):
        return NonJsonText(base64.b64encode(value).decode("ascii"), "binary")
    if isinstance(value, AbstractSet):
        return NonJsonText(json.dumps(list(value), default=str), "set")
    if isinstance(value, TaggedScalar):
        return NonJsonText(str(value), "tagged scalar")
    return NonJsonText(str(value), type(value).__name__)


def _settle(document: object, name: str, caps: loader.Caps) -> tuple[JsonValue, dict[Location, str]]:
    """Plain dicts and lists with string keys, under the depth and alias caps, and the text of each YAML boolean."""
    seen: set[int] = set()
    expansions = 0
    texts: dict[Location, str] = {}

    def visit(node: object, depth: int, where: Location) -> JsonValue:
        nonlocal expansions
        if isinstance(node, SourceBool):
            texts[where] = node.text
        if not isinstance(node, dict | list):
            return _scalar(node)
        if depth > caps.depth:
            raise CapError(name, "depth", caps.depth)
        # A container met twice is an alias; walking it again is the expansion a reader of the
        # document performs, so the count grows as fast as the expanded document does.
        if id(node) in seen:
            expansions += 1
            if expansions > caps.aliases:
                raise CapError(name, "aliases", caps.aliases)
        seen.add(id(node))
        if isinstance(node, list):
            return [visit(item, depth + 1, (*where, index)) for index, item in enumerate(node)]
        # YAML reads `200:` as an integer key; JSON Pointer tokens are strings, so it becomes "200".
        return {_key(key): visit(item, depth + 1, (*where, _key(key))) for key, item in node.items()}

    return visit(document, 1, ()), texts


def _key(key: object) -> str:
    plain = _scalar(key)
    return plain if isinstance(plain, str) else json.dumps(plain)


def _parse_json(raw: bytes) -> object:
    # NaN, Infinity and -Infinity are numbers to Python's parser and to YAML's `.nan`: they keep the author's text.
    return json.loads(
        raw,
        parse_int=lambda text: SourceInt(int(text), text),
        parse_float=lambda text: SourceFloat(float(text), text),
        parse_constant=lambda text: SourceFloat(float(text), text),
    )


# Past the byte cap a source is read on only when it plainly is a stream of documents, whose cap is each one's own:
# a lone document over the cap is refused on the bytes read, before anything is parsed.
_SEPARATOR_LINE = r"\n(---|\.\.\.)(?=\s|$)"
_SEPARATOR = re.compile(_SEPARATOR_LINE.encode())
_SEPARATOR_TEXT = re.compile(_SEPARATOR_LINE)


def _parse_yaml(raw: bytes, is_measured: bool) -> list[tuple[object, int]]:
    """Every document of the stream, in order: one for a file without `---` separators. With `is_measured` each comes
    with its size in bytes, else with 0: only a source over the byte cap needs the sizes."""
    yaml = YAML(typ="rt")
    yaml.Constructor = _Constructor
    documents = list(yaml.load_all(raw))
    if not is_measured:
        return [(item, 0) for item in documents]
    constructor = yaml.constructor
    text = constructor.text.removesuffix("\0")  # the reader ends its buffer with a NUL

    def measure(start: int, end: int) -> int:
        # A document runs to the separator line that follows it, its trailing newline and whitespace counted, as the
        # bytes of a document alone are: the node's own end falls before a flow mapping's padding.
        following = _SEPARATOR_TEXT.search(text, max(end - 1, 0))
        return len(text[start : following.start() + 1 if following else len(text)].encode())

    return [(item, measure(start, end)) for item, (start, end) in zip(documents, constructor.spans, strict=True)]


def _read(source: Path | str | bytes, caps: loader.Caps, label: str | None) -> tuple[str, bytes]:
    if isinstance(source, Path):
        with source.open("rb") as file:
            raw = file.read(caps.bytes + 1)
            if len(raw) > caps.bytes:
                # The first document may end anywhere up to the cap, comments before it not counted, so the whole file
                # is searched for a separator, mapped so that a lone document costs no memory to refuse.
                with mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as whole:
                    if _SEPARATOR.search(whole):
                        if len(whole) > STREAM_BYTES_FACTOR * caps.bytes:
                            raise CapError(label or source.name, "stream bytes", STREAM_BYTES_FACTOR * caps.bytes)
                        raw += file.read()
            return source.name, raw
    if isinstance(source, str | bytes):
        try:
            return "document", source.encode() if isinstance(source, str) else source
        except UnicodeEncodeError as error:
            raise LoadError("document", f"cannot be encoded: {error}") from error
    raise TypeError(
        f"a document is {_ACCEPTED}, not {type(source).__name__}: a parsed object has lost the author's text"
    )


def parse(
    source: Path | str | bytes, mapping: Mapping, caps: loader.Caps = loader.DEFAULT_CAPS, *, label: str | None = None
) -> list[ParsedDocument]:
    """The documents of a source: a file is parsed by its name (`.json` as JSON, anything else as YAML), text as JSON
    and then as YAML. A YAML stream gives one document for each of its parts, named by the source's name (`label` when
    the caller gave one, else the path as given or "document") and the part's position, `name[1]`; any other source
    gives one, named `label` or, as before, the file's name or "document".

    Raises LoadError for input that cannot be parsed, encoded or is not an object or an array, and CapError past the
    caps' byte, depth or alias count, or past its unit count, which is the nodes the mapping's unit types select; the
    caps apply to each document of a stream; a source over the byte cap that is not a stream of documents is refused
    unparsed.
    """
    name, raw = _read(source, caps, label)
    if len(raw) > caps.bytes and not _SEPARATOR.search(raw):
        raise CapError(name if label is None else label, "bytes", caps.bytes)
    if len(raw) > STREAM_BYTES_FACTOR * caps.bytes:
        raise CapError(name if label is None else label, "stream bytes", STREAM_BYTES_FACTOR * caps.bytes)
    stream = str(source) if isinstance(source, Path) else name
    name = name if label is None else label
    try:
        if isinstance(source, Path):
            parsed = (
                [(_parse_json(raw), len(raw))] if source.suffix == ".json" else _parse_yaml(raw, len(raw) > caps.bytes)
            )
        else:
            try:
                parsed = [(_parse_json(raw), len(raw))]
            except ValueError:
                parsed = _parse_yaml(raw, len(raw) > caps.bytes)
    except (ValueError, YAMLError) as error:
        raise LoadError(name, f"cannot be parsed: {error}") from error
    except RecursionError as error:
        # The parsers recurse once per nesting level, so input this deep never reaches the depth walk.
        raise CapError(name, "depth", caps.depth) from error
    sha256 = hashlib.sha256(raw).hexdigest()
    # An empty part of a stream (a lone `---`, a part of comments) holds no document.
    parts = [(position, item, size) for position, (item, size) in enumerate(parsed) if item is not None]
    if len(parts) > 1:
        stream = stream if label is None else label
        names = [f"{stream}[{position}]" for position, _, _ in parts]
    else:
        names = [name]
        parts = parts or [(0, None, 0)]
    for part_name, (_, _, size) in zip(names, parts, strict=True):
        if size > caps.bytes:
            raise CapError(part_name, "bytes", caps.bytes)
    return [
        _settle_document(item, part_name, mapping, caps, sha256, source)
        for part_name, (_, item, _) in zip(names, parts, strict=True)
    ]


def _settle_document(
    item: object, name: str, mapping: Mapping, caps: loader.Caps, sha256: str, source: Path | str | bytes
) -> ParsedDocument:
    value, boolean_text = _settle(item, name, caps)
    # A bare string is what text that names a file parses to; the unit count and the version check would read it
    # as JSON text and raise a JSONDecodeError of their own.
    if not isinstance(value, dict | list):
        hint = "" if isinstance(source, Path) else "; a str is the document's own text, so pass Path(...) for a file"
        raise LoadError(name, f"is a single value, not an object or an array{hint}")
    units = sum(1 for unit in mapping.unit_types.values() if unit.path for _ in JSONPATH.finditer(unit.path, value))
    if units > caps.units:
        raise CapError(
            name,
            "units",
            caps.units,
            f"the document has {units:,} units, and every primary unit is embedded unless the ranking is "
            '"lexical"; raise the cap with max_units',
        )
    return ParsedDocument(name, value, boolean_text, sha256)
