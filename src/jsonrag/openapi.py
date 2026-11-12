"""The OpenAPI adapter: the one class that knows OpenAPI's structure.

It reads 2.0, 3.0 and 3.1 natively and converts nothing: 2.0 definitions and root parameters and
responses take the roles of their 3.x components, so every unit id points into the document as given.
"""
import json
import re
from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from urllib.parse import unquote, urlparse

import tiktoken
from pydantic import JsonValue

from jsonrag.contracts import (
    CycleFlag,
    Diagnostic,
    Edge,
    InheritedValue,
    Leaf,
    LeafClass,
    Position,
    UnitGraph,
    UnitRecord,
)
from jsonrag.loader import DEFAULT_CAPS, CapError, Caps, LoadError, NonJsonText, Source, load, locate
from jsonrag.pointers import escape, resolve, unescape
from jsonrag.protocols import Adapter

_FILTERABLE_KEYS = frozenset({
    "in", "type", "format", "style", "required", "deprecated", "operationId", "tags", "enum", "const",
    "readOnly", "writeOnly",
})
_EMBEDDABLE_KEYS = frozenset({"summary", "description", "title", "x-llm-description"})
_EMBEDDABLE_PRECEDENCE = ("x-speakeasy-mcp.description", "x-mcp.description", "description", "summary")
_METHODS = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})
_INHERITED_KEYS = frozenset({"parameters", "servers"})  # path item keys that apply to its operations
# Keywords whose mapping is keyed by names: an x- or $ref key in one is a name, such as Kubernetes'
# x-kubernetes-validations property, not an extension or a reference. The entries' values are schemas
# again, so a property named properties (Azure's ARM documents hold many) is not a name map.
_NAME_MAPS = frozenset({"properties", "patternProperties", "definitions", "$defs", "dependentSchemas", "schemas"})


@dataclass(frozen=True)
class _Rules:
    version: str
    key: str  # the root key that declares the version
    components: dict[tuple[str, ...], str]  # the maps whose entries are units, to their unit type
    missing_paths: Literal["warning", "info"]


_COMPONENTS = {
    ("components", "schemas"): "schema",
    ("components", "parameters"): "parameter",
    ("components", "responses"): "response",
}
_RULES = {
    (2, 0): _Rules(
        "2.0",
        "swagger",
        {("definitions",): "schema", ("parameters",): "parameter", ("responses",): "response"},
        "warning",
    ),
    (3, 0): _Rules("3.0", "openapi", _COMPONENTS, "warning"),
    # 3.1 made the paths object optional, so its absence is noted rather than warned about.
    (3, 1): _Rules("3.1", "openapi", _COMPONENTS, "info"),
}


@dataclass(frozen=True)
class _Version:
    key: str
    declared: str
    rules: _Rules | None  # None when this adapter reads no version of the declared major
    is_exact: bool


def _read_version(document: JsonValue) -> _Version | None:
    if not isinstance(document, dict):
        return None
    name = next((name for name in ("openapi", "swagger") if name in document), None)
    if name is None:
        return None
    value = document[name]
    declared = value if isinstance(value, str) else json.dumps(value)
    match = re.match(r"(\d+)\.(\d+)", declared)
    major, minor = (int(match[1]), int(match[2])) if match else (-1, -1)
    readable = sorted(known for known, rules in _RULES.items() if rules.key == name and known[0] == major)
    if (major, minor) in readable:
        return _Version(name, declared, _RULES[major, minor], is_exact=True)
    # An unknown minor of a known major is read under the latest known minor of that major.
    return _Version(name, declared, _RULES[readable[-1]] if readable else None, is_exact=False)


class OpenApiAdapter(Adapter):
    """A document's uri, the document part of every unit id, is its path relative to root (a workload
    directory), the name the gold labels use, so ids do not depend on the machine."""

    def __init__(self, root: Path | None = None, caps: Caps = DEFAULT_CAPS) -> None:
        """A relative-file reference is resolved against the document's own directory under root and
        followed only to a file under root; with no root, no file is followed."""
        self._root = root
        self._caps = caps

    @property
    def family(self) -> str:
        return "openapi"

    @property
    def filterable_keys(self) -> frozenset[str]:
        return _FILTERABLE_KEYS

    @property
    def embeddable_keys(self) -> frozenset[str]:
        return _EMBEDDABLE_KEYS

    @property
    def embeddable_precedence(self) -> tuple[str, ...]:
        return _EMBEDDABLE_PRECEDENCE

    def classify(self, key: str, value: Leaf) -> LeafClass:
        """The class of a leaf that is not a reference, by its nearest object key and this adapter's key
        sets, so an adapter that serves other key sets assigns other classes."""
        if key in self.filterable_keys or isinstance(value, bool):
            return "F"
        if key in self.embeddable_keys and isinstance(value, str):
            return "T"
        return "V"

    def detect(self, document: JsonValue) -> str | None:
        version = _read_version(document)
        return version.declared if version and version.rules else None

    def build(self, document: JsonValue, uri: str, sha256: str) -> UnitGraph:
        """The unit graph, with the parsed document attached. Raises CapError past the unit-count cap.

        A unit's size is the o200k_base token count of its subtree as minified JSON, descendant units cut.
        """
        version = _read_version(document)
        if version is None or version.rules is None or not isinstance(document, dict):
            message = (
                f"{version.key} {version.declared} is not a version this adapter reads"
                if version
                else "the document declares neither openapi nor swagger"
            )
            pointer = f"/{version.key}" if version else ""
            diagnostic = Diagnostic(
                code="version.unknown", severity="warning", document=uri, pointer=pointer, message=message
            )
            graph = UnitGraph(document=uri, sha256=sha256, diagnostics=(diagnostic,))
        else:
            builder = _Build(document, uri, version, version.rules, self._root, self._caps, self.classify)
            graph = builder.make_graph(sha256)
        graph.attach(document, sha256)
        return graph


@dataclass
class _Leaf:
    path: str
    leaf_class: LeafClass
    value: Leaf


@dataclass
class _Unit:
    pointer: str
    kind: str
    display_name: str
    parent: "_Unit | None"
    position: Position | None
    children: list["_Unit"] = field(default_factory=list)
    leaves: list[_Leaf] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    size: int = 0


@dataclass
class _Ref:
    unit: _Unit
    path: str  # of the $ref string, relative to the unit root
    site: str  # the same, from the document root
    reference: str
    target: str | None = None
    local: str | None = None  # the target's pointer, when it is in this document
    cycle: tuple[CycleFlag, ...] | None = None


class _Build:
    def __init__(
        self,
        document: dict[str, JsonValue],
        uri: str,
        version: _Version,
        rules: _Rules,
        root: Path | None,
        caps: Caps,
        classify: Callable[[str, Leaf], LeafClass],
    ) -> None:
        self.document = document
        self.uri = uri
        self.version = version
        self.rules = rules
        self.root = root.resolve() if root else None
        self.caps = caps
        self.classify = classify
        self.encoding = tiktoken.get_encoding("o200k_base")
        self.units: list[_Unit] = []
        self.refs: list[_Ref] = []
        self.diagnostics: list[Diagnostic] = []
        self.fetched: dict[str, Source | str] = {}

    def make_graph(self, sha256: str) -> UnitGraph:
        if not self.version.is_exact:
            self.diagnose(
                "version.unknown",
                "warning",
                f"/{self.version.key}",
                f"{self.version.key} {self.version.declared} is not a version this adapter reads; "
                f"read as {self.rules.version}",
            )
        if not isinstance(self.document.get("paths"), dict):
            self.diagnose("structure.missing_paths", self.rules.missing_paths, "", "the document has no paths object")
        info = self.document.get("info")
        title = info.get("title") if isinstance(info, dict) else None
        name = title if isinstance(title, str) and title else self.uri
        self.start(self.document, "", (), "spec_card", name, None, locate(self.document))
        self.link()
        return UnitGraph(
            document=self.uri,
            sha256=sha256,
            units=tuple(self.record(unit) for unit in self.units),
            diagnostics=tuple(self.diagnostics),
        )

    def diagnose(self, code: str, severity: Literal["warning", "info"], pointer: str, message: str) -> None:
        self.diagnostics.append(
            Diagnostic(code=code, severity=severity, document=self.uri, pointer=pointer, message=message)
        )

    def start(
        self,
        node: JsonValue,
        pointer: str,
        path: tuple[str, ...],
        kind: str,
        display_name: str,
        parent: _Unit | None,
        position: Position | None,
    ) -> None:
        unit = _Unit(pointer, kind, display_name, parent, position)
        if parent:
            parent.children.append(unit)
        self.units.append(unit)
        if len(self.units) > self.caps.units:
            raise CapError(self.uri, "units", self.caps.units)
        own = self.visit(node, unit, path, pointer, path[-1] if path else "", is_opaque=False, is_name_map=False)
        unit.size = len(self.encoding.encode_ordinary(json.dumps(own, separators=(",", ":"), ensure_ascii=False)))

    def detect_kind(self, path: tuple[str, ...], node: JsonValue, unit: _Unit) -> tuple[str, str] | None:
        if len(path) == 2 and path[0] == "paths" and isinstance(node, dict) and not path[1].startswith("x-"):
            return "path_item", path[1]
        if unit.kind == "path_item" and len(path) == 3 and path[2] in _METHODS and isinstance(node, dict):
            return "operation", f"{path[2].upper()} {path[1]}"
        kind = self.rules.components.get(path[:-1])
        return (kind, f"{kind}:{path[-1]}") if kind else None

    def visit(
        self,
        node: JsonValue,
        unit: _Unit,
        path: tuple[str, ...],
        pointer: str,
        key: str,
        is_opaque: bool,
        is_name_map: bool,
    ) -> JsonValue:
        """Assign every leaf under node to unit, starting the descendant units it meets. Returns node with
        those units cut, the unit's own content. key is the nearest object key; is_opaque is True inside an
        x- extension, whose $ref values OpenAPI leaves free-form; is_name_map is True when node's keys are
        names: it sits under a name-map keyword in a mapping that is not itself a name map."""
        if isinstance(node, dict) and node:
            own = {}
            for name, item in node.items():
                child_path, child_pointer = (*path, name), f"{pointer}/{escape(name)}"
                kind = self.detect_kind(child_path, item, unit)
                if kind:
                    self.start(item, child_pointer, child_path, *kind, unit, locate(node, name))
                    continue
                self.check_shape(child_path, child_pointer, item, unit)
                if name == "$ref" and not is_opaque and not is_name_map:
                    if isinstance(item, str):
                        relative = child_pointer[len(unit.pointer) :]
                        unit.leaves.append(_Leaf(relative, "R", item))
                        self.refs.append(_Ref(unit, relative, child_pointer, item))
                        own[name] = item
                        continue
                    self.diagnose("structure.ref_not_string", "warning", child_pointer, "a $ref that is not a string")
                extension = name.startswith("x-") and not is_name_map
                child_is_name_map = name in _NAME_MAPS and not is_name_map
                own[name] = self.visit(
                    item, unit, child_path, child_pointer, name, is_opaque or extension, child_is_name_map
                )
            return own
        if isinstance(node, list) and node:
            return [
                self.visit(item, unit, (*path, str(index)), f"{pointer}/{index}", key, is_opaque, is_name_map=False)
                for index, item in enumerate(node)
            ]
        if isinstance(node, NonJsonText):
            self.diagnose("yaml.not_json", "warning", pointer, f"a YAML {node.kind} has no JSON form; its text is kept")
            node = str(node)
        value: Leaf = () if isinstance(node, list) else {} if isinstance(node, dict) else node
        unit.leaves.append(_Leaf(pointer[len(unit.pointer) :], self.classify(key, value), value))
        return node

    def check_shape(self, path: tuple[str, ...], pointer: str, node: JsonValue, unit: _Unit) -> None:
        """Warn where a path item or an operation is not a mapping; it is read as plain content."""
        if len(path) == 2 and path[0] == "paths" and not path[1].startswith("x-") and not isinstance(node, dict):
            self.diagnose("structure.path_item_not_mapping", "warning", pointer, "a path item that is not a mapping")
        elif unit.kind == "path_item" and len(path) == 3 and path[2] in _METHODS and not isinstance(node, dict):
            self.diagnose("structure.operation_not_mapping", "warning", pointer, "an operation that is not a mapping")

    def link(self) -> None:
        for ref in self.refs:
            ref.target = self.find(ref)
            uri, _, pointer = (ref.target or "").partition("#")
            ref.local = pointer if uri == self.uri else None
        local = [ref for ref in self.refs if ref.local is not None]
        order = sorted(range(len(local)), key=lambda index: local[index].site)
        sites = [local[index].site for index in order]
        inside: dict[str, list[int]] = {}

        def list_successors(index: int) -> list[int]:
            """The references met when the target of reference index is expanded: those sited under it."""
            target = local[index].local or ""
            if target not in inside:
                # "0" follows "/" in code point order, so this slice is every site starting with target + "/".
                inside[target] = order[bisect_left(sites, target + "/") : bisect_left(sites, target + "0")]
            return inside[target]

        for component in _find_strong_components(len(local), list_successors):
            if len(component) == 1 and component[0] not in list_successors(component[0]):
                continue
            members = sorted(component)
            for index in members:
                local[index].cycle = self.flag_cycle(local[index])
            targets = list(dict.fromkeys(local[index].local for index in members))
            self.diagnose(
                "ref.cycle",
                "info",
                local[members[0]].site,
                f"reference cycle through {', '.join(f'#{target}' for target in targets)}",
            )
        for ref in self.refs:
            ref.unit.edges.append(
                Edge(
                    type="ref",
                    source=self.identify(ref.unit),
                    path=ref.path,
                    reference=ref.reference,
                    target=ref.target,
                    cycle=ref.cycle,
                )
            )

    def find(self, ref: _Ref) -> str | None:
        """The id of the node the reference names, or None after diagnosing why it names none."""
        location, _, fragment = ref.reference.partition("#")
        pointer = unquote(fragment)
        uri, document = self.uri, self.document
        if location:
            address = urlparse(location)
            if address.scheme or address.netloc:
                self.diagnose("ref.remote", "warning", ref.site, f"{ref.reference} is a remote URL, never fetched")
                return None
            root = self.root
            path = (root / self.uri).parent.joinpath(unquote(location)).resolve() if root else None
            if root is None or path is None or not path.is_relative_to(root):
                self.diagnose("ref.out_of_root", "warning", ref.site, f"{ref.reference} lies outside the root")
                return None
            uri = path.relative_to(root).as_posix()
            source = self.fetch(root, uri)
            if isinstance(source, str):
                self.diagnose("ref.dangling", "warning", ref.site, f"{ref.reference}: {source}")
                return None
            document = source.document
        try:
            resolve(document, pointer)
        except LookupError:
            self.diagnose("ref.dangling", "warning", ref.site, f"{ref.reference} names nothing in {uri}")
            return None
        return f"{uri}#{pointer}"

    def fetch(self, root: Path, uri: str) -> Source | str:
        """The referenced document, or why it cannot be read, which makes the reference dangling. The
        reason names the file by its uri, never its absolute path, so the graph is the same on any machine."""
        if uri not in self.fetched:
            try:
                self.fetched[uri] = load(root, uri, self.caps)
            except LoadError as error:
                self.fetched[uri] = str(error)
            except OSError as error:
                self.fetched[uri] = f"{uri}: {error.strerror or type(error).__name__}"
        return self.fetched[uri]

    def flag_cycle(self, ref: _Ref) -> tuple[CycleFlag, ...]:
        """How a cycle through this edge can end: an empty array, another branch of a oneOf, anyOf or allOf,
        or not at all when only required properties lead to it. Empty when an optional property ends it."""
        tokens = ref.path.split("/")[1:-1]  # escaped, without the trailing $ref
        array = polymorphic = False
        required = True
        prefix, index = ref.unit.pointer, 0
        while index < len(tokens):
            token = tokens[index]
            if token == "properties" and index + 1 < len(tokens):
                schema = resolve(self.document, prefix)
                names = schema.get("required") if isinstance(schema, dict) else None
                name = unescape(tokens[index + 1])
                required = required and isinstance(names, list) and name in names
                prefix, index = f"{prefix}/properties/{tokens[index + 1]}", index + 2
                continue
            array = array or token == "items"
            polymorphic = polymorphic or token in ("oneOf", "anyOf", "allOf")
            required = False
            prefix, index = f"{prefix}/{token}", index + 1
        if array or polymorphic:
            return (*(("array",) if array else ()), *(("polymorphic",) if polymorphic else ()))
        return ("required_only",) if required else ()

    def identify(self, unit: _Unit) -> str:
        return f"{self.uri}#{unit.pointer}"

    def list_inherited(self, operation: _Unit, path_item: _Unit) -> tuple[InheritedValue, ...]:
        """The path item's parameters and servers that apply to the operation. OpenAPI lets an operation
        override a path-level parameter by declaring one with the same name and in, and replace the
        path-level servers by declaring its own."""
        own, shared = resolve(self.document, operation.pointer), resolve(self.document, path_item.pointer)
        own_parameters = own.get("parameters") if isinstance(own, dict) else None
        shared_parameters = shared.get("parameters") if isinstance(shared, dict) else None
        declared = {
            self.read_parameter_key(parameter)
            for parameter in (own_parameters if isinstance(own_parameters, list) else ())
        }
        overridden = [
            f"/parameters/{index}"
            for index, parameter in enumerate(shared_parameters if isinstance(shared_parameters, list) else ())
            if (key := self.read_parameter_key(parameter)) is not None and key in declared
        ]
        if isinstance(own, dict) and "servers" in own:
            overridden.append("/servers")
        return tuple(
            InheritedValue(
                source=self.identify(path_item), path=leaf.path, leaf_class=leaf.leaf_class, value=leaf.value
            )
            for leaf in path_item.leaves
            if leaf.path.partition("/")[2].partition("/")[0] in _INHERITED_KEYS
            and not any(leaf.path == prefix or leaf.path.startswith(prefix + "/") for prefix in overridden)
        )

    def read_parameter_key(self, parameter: JsonValue) -> tuple[str, str] | None:
        """The name and in that identify a parameter, local references followed; None when it has none."""
        seen: set[str] = set()
        while isinstance(parameter, dict) and isinstance(ref := parameter.get("$ref"), str) and ref.startswith("#"):
            if ref in seen:
                return None
            seen.add(ref)
            try:
                parameter = resolve(self.document, unquote(ref[1:]))
            except LookupError:
                return None
        if isinstance(parameter, dict):
            name, place = parameter.get("name"), parameter.get("in")
            if isinstance(name, str) and isinstance(place, str):
                return name, place
        return None

    def record(self, unit: _Unit) -> UnitRecord:
        unit_id = self.identify(unit)
        parent = self.identify(unit.parent) if unit.parent else None
        children = tuple(self.identify(child) for child in unit.children)
        structural = [Edge(type="parent", source=unit_id, target=parent)] if parent else []
        structural += [Edge(type="child", source=unit_id, target=child) for child in children]
        inherited = self.list_inherited(unit, unit.parent) if unit.kind == "operation" and unit.parent else ()
        return UnitRecord(
            id=unit_id,
            type=unit.kind,
            display_name=unit.display_name,
            version=self.version.declared,
            parent=parent,
            children=children,
            filterable={leaf.path: leaf.value for leaf in unit.leaves if leaf.leaf_class == "F"},
            text={leaf.path: str(leaf.value) for leaf in unit.leaves if leaf.leaf_class == "T"},
            other={leaf.path: leaf.value for leaf in unit.leaves if leaf.leaf_class == "V"},
            inherited=inherited,
            edges=(*structural, *unit.edges),
            size=unit.size,
            position=unit.position,
        )


def _find_strong_components(count: int, list_successors: Callable[[int], Sequence[int]]) -> list[list[int]]:
    """Tarjan's strongly connected components of nodes 0..count-1. Iterative: a reference chain within the
    caps can run deeper than Python's recursion limit, though Stripe's deepest is 77."""
    index = [-1] * count
    low = [0] * count
    on_stack = [False] * count
    stack: list[int] = []
    components: list[list[int]] = []
    counter = 0
    for start in range(count):
        if index[start] >= 0:
            continue
        index[start] = low[start] = counter
        counter += 1
        stack.append(start)
        on_stack[start] = True
        work = [(start, iter(list_successors(start)))]
        while work:
            node, pending = work[-1]
            for nxt in pending:
                if index[nxt] < 0:
                    index[nxt] = low[nxt] = counter
                    counter += 1
                    stack.append(nxt)
                    on_stack[nxt] = True
                    work.append((nxt, iter(list_successors(nxt))))
                    break
                if on_stack[nxt]:
                    low[node] = min(low[node], index[nxt])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[node])
                if low[node] == index[node]:
                    component = []
                    while True:
                        member = stack.pop()
                        on_stack[member] = False
                        component.append(member)
                        if member == node:
                            break
                    components.append(component)
    return components
