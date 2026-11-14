"""The card's embedded texts and breadcrumbs (plan section 2.1, factors E and H), composed at index time from a unit
graph and never stored in a unit record. A builder's text feeds the dense and the BM25 index alike: the provisional
Entry holds one tuple of texts that every retriever reads, so a breadcrumb level applies to both."""

import json
from collections.abc import Sequence
from typing import Literal, get_args

from pydantic import JsonValue

from jsonrag.contracts import Hit, Segment, UnitGraph, UnitRecord
from jsonrag.pointers import resolve, unescape

EmbeddedTextLevel = Literal["terse", "descriptive", "full", "multi-view"]
BreadcrumbLevel = Literal["none", "short", "long"]
EMBEDDED_TEXT_LEVELS: tuple[EmbeddedTextLevel, ...] = get_args(EmbeddedTextLevel)
BREADCRUMB_LEVELS: tuple[BreadcrumbLevel, ...] = get_args(BreadcrumbLevel)
_View = Literal["terse", "descriptive", "full"]

_VIEWS: dict[EmbeddedTextLevel, tuple[_View, ...]] = {
    "terse": ("terse",),
    "descriptive": ("descriptive",),
    "full": ("full",),
    "multi-view": ("terse", "descriptive", "full"),
}
_EXAMPLE_KEYS = frozenset({"example", "examples"})
# RFC 9535 section 2.7, a normalized name selector: these escapes, and \u00xx for the other control characters.
_ESCAPES = {"\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r", "'": "\\'", "\\": "\\\\"}


class UnitText:
    """The text builder of one embedded text level for segments of units (the operation and operation+component
    partitions): one text, or for multi-view the terse, descriptive and full texts, each under the breadcrumb.

    A component reads the same fields as an operation, its display name standing where an operation's method and
    path stand (an operation's display name is its method and path). A component schema reads its title where an
    operation reads its summary and its own property names where an operation reads its parameter names; its full
    text is the whole schema minus examples. A part the unit lacks is left out."""

    def __init__(self, level: EmbeddedTextLevel, breadcrumb: BreadcrumbLevel) -> None:
        self._views = _VIEWS[level]
        self._breadcrumb: BreadcrumbLevel = breadcrumb
        self._reader: _Graph | None = None

    def build(self, segment: Segment, graph: UnitGraph) -> tuple[str, ...]:
        if segment.leaf is not None:
            raise ValueError(f"{segment.units[0]} {segment.leaf} is a leaf segment, whose text LeafText builds")
        reader = self._reader = _Graph.reuse(self._reader, graph)
        units = [reader.units[unit_id] for unit_id in segment.units]
        crumb = reader.write_breadcrumb(self._breadcrumb, units[0].id.partition("#")[2], reader.list_titles(units[0]))
        return tuple(
            "\n".join(filter(None, (crumb, "\n".join(reader.write_view(view, unit) for unit in units))))
            for view in self._views
        )


class LeafText:
    """The text builder of the leaf partition: the leaf's RFC 9535 Normalized Path and its value, as phase 0
    embedded it, under the breadcrumb."""

    def __init__(self, breadcrumb: BreadcrumbLevel) -> None:
        self._breadcrumb: BreadcrumbLevel = breadcrumb
        self._reader: _Graph | None = None

    def build(self, segment: Segment, graph: UnitGraph) -> tuple[str, ...]:
        if segment.leaf is None:
            raise ValueError(f"{segment.units} is not a leaf segment; UnitText builds its text")
        pointer = segment.units[0].partition("#")[2] + segment.leaf
        path, value = _normalize(graph.resolve(""), pointer)
        text = f"{path}: {value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}"
        self._reader = _Graph.reuse(self._reader, graph)
        crumb = self._reader.write_breadcrumb(self._breadcrumb, pointer, (self._reader.title,))
        return ("\n".join(filter(None, (crumb, text))),)


def compose_chunk_text(hit: Hit, graph: UnitGraph, breadcrumb: BreadcrumbLevel) -> str:
    """A window-512 or recursive-json chunk's own text under the breadcrumb, graph being the unit graph of the
    chunk's document. The breadcrumb's pointer is the longest common prefix of the chunk's covered pointers."""
    if hit.document != graph.document:
        raise ValueError(f"a chunk of {hit.document} given the unit graph of {graph.document}")
    if breadcrumb == "none":
        return hit.text
    reader = _Graph(graph)
    crumb = reader.write_breadcrumb(breadcrumb, _share_prefix(hit.pointers), (reader.title,))
    return "\n".join(filter(None, (crumb, hit.text)))


class _Graph:
    """A unit graph's units by id, and its document title: the spec card's display name, info.title else the uri."""

    def __init__(self, graph: UnitGraph) -> None:
        self.graph = graph
        self.units = {unit.id: unit for unit in graph.units}
        root = self.units.get(f"{graph.document}#")
        self.title = root.display_name if root else graph.document

    @classmethod
    def reuse(cls, reader: "_Graph | None", graph: UnitGraph) -> "_Graph":
        """reader when it reads this very graph, else a new one: a builder reads one graph for many segments, and
        indexing its units on every call made leaf texts cost a scan of the graph each."""
        return reader if reader is not None and reader.graph is graph else cls(graph)

    def find_operation(self, pointer: str) -> UnitRecord | None:
        """The operation unit whose subtree holds the pointer. An operation holds no other unit."""
        tokens = pointer.split("/")
        for end in range(len(tokens), 0, -1):
            unit = self.units.get(f"{self.graph.document}#{'/'.join(tokens[:end])}")
            if unit is not None and unit.type == "operation":
                return unit
        return None

    def list_titles(self, unit: UnitRecord) -> tuple[str, ...]:
        """A unit's parent titles: the document title, then an operation's path item summary when it has one (a
        path item's description is not a title)."""
        parent = self.units.get(unit.parent or "")
        summary = parent.text.get("/summary") if parent is not None and unit.type == "operation" else None
        return (self.title, summary) if summary else (self.title,)

    def write_breadcrumb(self, level: BreadcrumbLevel, pointer: str, titles: Sequence[str]) -> str:
        """Short is the owning operation's method and path; long is the parent titles, that method and path and the
        full pointer. A part that is empty (no owning operation, the root pointer) is left out."""
        if level == "none":
            return ""
        operation = self.find_operation(pointer)
        method_path = operation.display_name if operation else ""
        if level == "short":
            return method_path
        return " > ".join(filter(None, (*titles, method_path, pointer)))

    def write_view(self, view: _View, unit: UnitRecord) -> str:
        headline = "/title" if unit.type == "schema" else "/summary"
        match view:
            case "terse":
                parts = (unit.display_name, unit.text.get(headline))
            case "descriptive":
                if unit.type == "schema":
                    label, names = "properties", self.list_property_names(unit)
                else:
                    label, names = "parameters", self.list_parameter_names(unit)
                parts = (
                    self.title,
                    unit.display_name,
                    unit.text.get(headline),
                    unit.text.get("/description"),
                    f"{label}: {', '.join(names)}" if names else None,
                )
            case "full":
                node = self.graph.resolve(unit.id.partition("#")[2])
                if isinstance(node, dict):
                    node = {key: value for key, value in node.items() if key != "requestBody"}
                    if parameters := self.list_parameters(unit):
                        node["parameters"] = parameters
                parts = (unit.display_name, json.dumps(_drop_examples(node), ensure_ascii=False, separators=(",", ":")))
        return "\n".join(filter(None, parts))

    def list_parameters(self, unit: UnitRecord) -> list[JsonValue]:
        """The parameters that apply to the unit as written, $refs kept: the path-level ones it inherits ahead of
        its own, as section 2.1's operation level copies them in."""
        inherited = dict.fromkeys(
            value.source.partition("#")[2] + "/".join(value.path.split("/")[:3])
            for value in unit.inherited
            if value.path.startswith("/parameters/")
        )
        node = self.graph.resolve(unit.id.partition("#")[2])
        own = node.get("parameters") if isinstance(node, dict) else None
        return [*(self.graph.resolve(pointer) for pointer in inherited), *(own if isinstance(own, list) else ())]

    def list_property_names(self, schema: UnitRecord) -> list[str]:
        """The schema's own properties keys, not those of schemas nested in it."""
        node = self.graph.resolve(schema.id.partition("#")[2])
        properties = node.get("properties") if isinstance(node, dict) else None
        return list(properties) if isinstance(properties, dict) else []

    def list_parameter_names(self, unit: UnitRecord) -> list[str]:
        """A $ref parameter is named by the parameter unit its ref edge targets."""
        holders = [unit, *(self.units[source] for source in {value.source for value in unit.inherited})]
        targets = {edge.reference: edge.target for holder in holders for edge in holder.edges if edge.type == "ref"}
        names = []
        for parameter in self.list_parameters(unit):
            if not isinstance(parameter, dict):
                continue
            name = parameter.get("name")
            if isinstance(ref := parameter.get("$ref"), str) and (target := self.units.get(targets.get(ref) or "")):
                name = target.other.get("/name")
            if isinstance(name, str):
                names.append(name)
        return names


def _drop_examples(node: JsonValue, key: str = "") -> JsonValue:
    """The node without its example and examples members. Under properties those names are properties, which stay."""
    if isinstance(node, dict):
        return {
            name: _drop_examples(value, name)
            for name, value in node.items()
            if name not in _EXAMPLE_KEYS or key == "properties"
        }
    if isinstance(node, list):
        return [_drop_examples(item, key) for item in node]
    return node


def _normalize(document: JsonValue, pointer: str) -> tuple[str, JsonValue]:
    """The RFC 9535 Normalized Path of the node a JSON Pointer names, and the node."""
    path, node = "$", document
    for token in pointer.split("/")[1:]:
        path += f"[{token}]" if isinstance(node, list) else f"[{_quote(unescape(token))}]"
        node = resolve(node, f"/{token}")
    return path, node


def _quote(name: str) -> str:
    return "'" + "".join(_ESCAPES.get(char, f"\\u{ord(char):04x}" if char < " " else char) for char in name) + "'"


def _share_prefix(pointers: Sequence[str]) -> str:
    """The longest common prefix of JSON Pointers, token by token: /a/bc and /a/bd share /a, not /a/b."""
    common: list[str] = []
    for tokens in zip(*(pointer.split("/") for pointer in pointers), strict=False):
        if len(set(tokens)) > 1:
            break
        common.append(tokens[0])
    return "/".join(common)
