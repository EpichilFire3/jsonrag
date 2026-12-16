"""The unit graph of one document, read through the mapping of its adapter.

The mapping's unit types select the units by JSONPath; this module knows nothing else about the family. Every unit is
identified by its pointer into the document as written, whatever coercion changed inside it. The legacy OpenAPI builder
(openapi.py) is the sibling: it reads the same facts from code, and this builder keeps its leaf rows, edges, cycle flags
and diagnostics so that a mapping-driven graph can be held against it.
"""

import json
from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlparse

from jsonpath_rfc9535 import JSONPathNode
from pydantic import JsonValue

from jsonrag.contracts import (
    CycleFlag,
    Diagnostic,
    Edge,
    InheritedValue,
    Leaf,
    LeafClass,
    UnitGraph,
    UnitRecord,
)
from jsonrag.document import ParsedDocument
from jsonrag.link_walk import find_holders
from jsonrag.loader import NonJsonText
from jsonrag.mapping import (
    JSONPATH,
    DisplayNamePart,
    IdProperty,
    InheritedContext,
    LinePart,
    ListPosition,
    Mapping,
    NamePart,
    Naming,
    UnitName,
)
from jsonrag.pointers import escape, follow_references, is_within, read_pointer, resolve, unescape
from jsonrag.schema_fields import list_field_units
from jsonrag.tokens import count_tokens, cut_tokens

Classify = Callable[[str, Leaf], LeafClass]


def write_line(
    parts: Sequence[LinePart | NamePart], *, display_name: str, pointer: str, node: JsonValue, document: JsonValue
) -> str:
    """The parts of a line that have a value, each with its prefix, joined by a space. A token is a key of the unit's
    own pointer, a pointer part the whole of it; a path is read from the unit's node, or from the document when the part says so.
    A name or a values part with `tokens` is cut to that many tokens."""
    tokens = [unescape(token) for token in pointer.split("/")[1:]]
    texts = []
    for part in parts:
        if isinstance(part, DisplayNamePart):
            texts.append(display_name if part.tokens is None else cut_tokens(display_name, part.tokens))
        elif part.kind == "token":
            text = tokens[part.token] if -len(tokens) <= part.token < len(tokens) else ""
            texts.append(part.prefix + (text.upper() if part.is_upper else text) if text else "")
        elif part.kind == "pointer":
            texts.append(part.prefix + pointer if pointer else "")
        else:
            found = JSONPATH.findall(part.path, document if part.root == "document" else node)
            text = ", ".join(
                value if isinstance(value, str) else json.dumps(value, ensure_ascii=False) for value in found
            )
            if part.words is not None:
                text = " ".join(text.split()[: part.words])
            text = part.prefix + text if text else ""
            texts.append(text if part.tokens is None else cut_tokens(text, part.tokens))
    return " ".join(text for text in texts if text)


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
    local: str | None = None  # the target's pointer
    cycle: tuple[CycleFlag, ...] | None = None


@dataclass
class _Named:
    pointer: str  # of the value
    reference: str  # the value as written
    unit: _Unit


def build_graph(parsed: ParsedDocument, mapping: Mapping, classify: Classify) -> UnitGraph:
    """The units the mapping's unit types select, their leaves classified, their references as edges, and the
    diagnostics of what the document holds that a graph cannot follow."""
    graph = _Build(parsed, mapping, classify).make_graph()
    graph.attach(parsed.value, parsed.sha256)
    return graph


class _Build:
    def __init__(self, parsed: ParsedDocument, mapping: Mapping, classify: Classify) -> None:
        self.parsed = parsed
        self.document = parsed.value
        self.name = parsed.name
        self.mapping = mapping
        self.classify = classify
        self.name_maps = frozenset(mapping.name_map_keys)
        # The first unit type that selects a node names it.
        self.selected: dict[str, str] = {}
        for kind, unit_type in mapping.unit_types.items():
            if unit_type.path is not None:
                for match in JSONPATH.finditer(unit_type.path, self.document):
                    self.selected.setdefault(_join(match.location), kind)
        # The fields of a component schema that nothing else uses are units of the type the mapping names; the field
        # rule selects them, and each is named by its enclosing unit and its path of field names.
        self.field_paths: dict[str, str] = {}
        components = mapping.component_schemas
        if components and components.field_units:
            for path in components.paths:
                for match in JSONPATH.finditer(path, self.document):
                    root = _join(match.location)
                    self.field_paths |= list_field_units(resolve(self.document, root), root)
            self.selected |= dict.fromkeys(self.field_paths, components.field_units)
        # An x- member is no unit where it would hold the units of another type: a path item, never a component. The
        # mapping says which: a type whose path another type's path continues.
        self.encloses = {
            kind
            for kind, unit_type in mapping.unit_types.items()
            if unit_type.path is not None
            and any(
                other is not unit_type and other.path is not None and other.path.startswith(unit_type.path)
                for other in mapping.unit_types.values()
            )
        }
        self.givers: dict[tuple[str, str], set[str]] = {}
        self.units: list[_Unit] = []
        self.refs: list[_Ref] = []
        self.diagnostics: list[Diagnostic] = []

    def make_graph(self) -> UnitGraph:
        self.visit(self.document, None, "", "", is_opaque=False, is_name_map=False, is_root=True)
        self.link()
        self.follow_links()
        return UnitGraph(
            document=self.name,
            sha256=self.parsed.sha256,
            units=tuple(self.record(unit) for unit in self.units),
            diagnostics=tuple(self.diagnostics),
        )

    def diagnose(self, code: str, severity: Literal["warning", "info"], pointer: str, message: str) -> None:
        self.diagnostics.append(
            Diagnostic(code=code, severity=severity, document=self.name, pointer=pointer, message=message)
        )

    def start(self, node: JsonValue, pointer: str, kind: str, parent: _Unit | None) -> None:
        if pointer in self.field_paths:
            enclosing = parent
            while enclosing and enclosing.kind == kind:
                enclosing = enclosing.parent
            name = " ".join(filter(None, (enclosing and enclosing.display_name, self.field_paths[pointer])))
        else:
            display_name = self.mapping.unit_types[kind].display_name
            assert display_name is not None, "only a field unit type has no display name"
            name = write_line(display_name, display_name="", pointer=pointer, node=node, document=self.document)
        unit = _Unit(pointer, kind, name or self.name, parent)
        if parent:
            parent.children.append(unit)
        self.units.append(unit)
        key = unescape(pointer.rpartition("/")[2])
        own = self.visit(node, unit, pointer, key, is_opaque=False, is_name_map=False)
        unit.size = count_tokens(json.dumps(own, separators=(",", ":"), ensure_ascii=False))

    def visit(
        self,
        node: JsonValue,
        unit: _Unit | None,
        pointer: str,
        key: str,
        *,
        is_opaque: bool,
        is_name_map: bool,
        is_root: bool = False,
    ) -> JsonValue:
        """Assign every leaf under node to unit, starting the descendant units it meets. Returns node with those
        units cut, the unit's own content. key is the nearest object key; is_opaque is True inside an x- extension,
        whose $ref values are free-form; is_name_map is True when node's keys are names: it sits under a name-map
        keyword in a mapping that is not itself a name map. A node outside every unit holds no leaf."""
        if is_root and (kind := self.selected.get("")):
            self.start(node, pointer, kind, None)
            return node
        if isinstance(node, dict) and node:
            own = {}
            for name, item in node.items():
                child = f"{pointer}/{escape(name)}"
                extension = name.startswith("x-") and not is_name_map
                if (kind := self.selected.get(child)) and not (is_opaque or extension and kind in self.encloses):
                    self.start(item, child, kind, unit)
                    continue
                if name == "$ref" and not is_opaque and not is_name_map:
                    if isinstance(item, str):
                        if unit:
                            relative = child[len(unit.pointer) :]
                            unit.leaves.append(_Leaf(relative, "R", item))
                            self.refs.append(_Ref(unit, relative, child, item))
                        own[name] = item
                        continue
                    self.diagnose("structure.ref_not_string", "warning", child, "a $ref that is not a string")
                own[name] = self.visit(
                    item,
                    unit,
                    child,
                    name,
                    is_opaque=is_opaque or extension,
                    is_name_map=name in self.name_maps and not is_name_map,
                )
            return own
        if isinstance(node, list) and node:
            items: list[JsonValue] = []
            for index, item in enumerate(node):
                child = f"{pointer}/{index}"
                if (kind := self.selected.get(child)) and not is_opaque:
                    self.start(item, child, kind, unit)
                else:
                    items.append(self.visit(item, unit, child, key, is_opaque=is_opaque, is_name_map=False))
            return items
        if isinstance(node, NonJsonText):
            self.diagnose("yaml.not_json", "warning", pointer, f"a YAML {node.kind} has no JSON form; its text is kept")
            node = str(node)
        value: Leaf = () if isinstance(node, list) else {} if isinstance(node, dict) else node
        if unit:
            unit.leaves.append(_Leaf(pointer[len(unit.pointer) :], self.classify(key, value), value))
        return node

    def link(self) -> None:
        for ref in self.refs:
            ref.target = self.find(ref)
            ref.local = ref.target.partition("#")[2] if ref.target else None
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

    def follow_links(self) -> None:
        """Each link of the mapping as edges: for every holder node, from the linking unit to each unit a value names."""
        owners = {unit.pointer: unit for unit in self.units}
        indexes: dict[tuple[str, Naming], dict[str, list[_Unit]]] = {}
        holders = find_holders([link.path for link in self.mapping.links], self.document)
        for link, found in zip(self.mapping.links, holders, strict=True):
            for holder in found:
                holder_pointer = _join(holder.location)
                if link.source is None:
                    pointer = holder_pointer
                    while pointer and pointer not in owners:
                        pointer = pointer.rpartition("/")[0]
                    around = owners.get(pointer)
                    if around is None:
                        self.diagnose("link.no_unit", "warning", holder_pointer, "a link held outside every unit")
                    linking = [around] if around else []
                else:
                    linking = [named.unit for named in self.read_names(link.source, holder, indexes)]
                for target in self.read_names(link.target, holder, indexes):
                    for source in linking:
                        inside = target.pointer.startswith(f"{source.pointer}/")
                        source.edges.append(
                            Edge(
                                type="name",
                                source=self.identify(source),
                                path=target.pointer[len(source.pointer) :] if inside else None,
                                reference=target.reference,
                                target=self.identify(target.unit),
                            )
                        )

    def read_names(
        self, naming: UnitName, holder: JSONPathNode, indexes: dict[tuple[str, Naming], dict[str, list[_Unit]]]
    ) -> list[_Named]:
        """The values of the holder that each name exactly one unit. A value that names none or several is a
        diagnostic at its pointer, and names no unit."""
        holder_pointer = _join(holder.location)
        values = [(match.location, match.value) for match in JSONPATH.finditer(naming.values, holder.value)]
        if (naming.unit_type, naming.by) not in indexes:
            indexes[naming.unit_type, naming.by] = self.index_units(naming)
        index = indexes[naming.unit_type, naming.by]
        # The tokens of the holder's pointer that bound the lookup, each still escaped as in a unit's pointer.
        scope = "".join(f"/{token}" for token in holder_pointer.split("/")[1 : 1 + naming.scope_depth])
        found = []
        for parts, value in values:
            pointer = holder_pointer + _join(parts)
            name = _write_name(naming, value)
            named = [unit for unit in index.get(name, ()) if is_within(unit.pointer, scope)] if name else []
            if len(named) == 1:
                found.append(_Named(pointer, str(value), named[0]))
                continue
            what = "names no unit" if not named else f"names {len(named)} units"
            self.diagnose(
                "link.unresolved" if not named else "link.ambiguous",
                "warning",
                pointer,
                f"the value {value!r} {what} of type {naming.unit_type}",
            )
        return found

    def index_units(self, naming: UnitName) -> dict[str, list[_Unit]]:
        """The units of the type by the names the mapping gives them: an id the unit holds, the key it sits under in
        a name map, or its position in a list."""
        index: dict[str, list[_Unit]] = {}
        for unit in self.units:
            if unit.kind != naming.unit_type:
                continue
            parent, _, token = unit.pointer.rpartition("/")
            around = resolve(self.document, parent) if unit.pointer else None
            if isinstance(naming.by, IdProperty):
                values = JSONPATH.findall(naming.by.path, resolve(self.document, unit.pointer))
                names = [str(v) for v in values if isinstance(v, str | int) and not isinstance(v, bool)]
            elif isinstance(naming.by, ListPosition):
                names = [token] if isinstance(around, list) else []
            else:
                names = [unescape(token)] if isinstance(around, dict) else []
            for name in dict.fromkeys(names):
                index.setdefault(name, []).append(unit)
        return index

    def find(self, ref: _Ref) -> str | None:
        """The id of the node the reference names, or None after diagnosing why it names none. Only a reference
        within this document is followed: a document built from a path or from text has no directory."""
        location, _, fragment = ref.reference.partition("#")
        if location:
            address = urlparse(location)
            if address.scheme or address.netloc:
                self.diagnose("ref.remote", "warning", ref.site, f"{ref.reference} is a remote URL, never fetched")
            else:
                self.diagnose("ref.out_of_root", "warning", ref.site, f"{ref.reference} names another file, never read")
            return None
        pointer = read_pointer(f"#{fragment}")
        try:
            resolve(self.document, pointer)
        except LookupError:
            self.diagnose("ref.dangling", "warning", ref.site, f"{ref.reference} names nothing in {self.name}")
            return None
        return f"{self.name}#{pointer}"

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
        return f"{self.name}#{unit.pointer}"

    def list_inherited(self, unit: _Unit) -> tuple[InheritedValue, ...]:
        found: list[InheritedValue] = []
        for rule in self.mapping.inherited_context:
            if rule.unit_type != unit.kind:
                continue
            if rule.mode == "nearest":
                found.extend(self.inherit_nearest(rule, unit))
                continue
            ancestor = unit.parent
            while ancestor and ancestor.kind != rule.ancestor:
                ancestor = ancestor.parent
            if ancestor:
                found.extend(self.inherit(rule, unit, ancestor))
        return tuple(found)

    def inherit_nearest(self, rule: InheritedContext, unit: _Unit) -> list[InheritedValue]:
        """The value of the nearest ancestor that has one, when the unit has none of its own. A null is no value."""
        node: JsonValue = resolve(self.document, unit.pointer)
        for name in rule.unit_path or (rule.key,):
            node = node.get(name) if isinstance(node, dict) else None
        if node is not None:
            return []
        if rule.ancestor_path:
            return self.inherit_from_object(rule, unit)
        ancestor = unit.parent
        while ancestor and not (
            rule.ancestor in (None, ancestor.kind)
            and isinstance(shared := resolve(self.document, ancestor.pointer), dict)
            and shared.get(rule.key) is not None
        ):
            ancestor = ancestor.parent
        if ancestor is None:
            return []
        return [
            InheritedValue(source=self.identify(ancestor), path=leaf.path, leaf_class=leaf.leaf_class, value=leaf.value)
            for leaf in ancestor.leaves
            if leaf.path.partition("/")[2].partition("/")[0] == escape(rule.key)
        ]

    def inherit_from_object(self, rule: InheritedContext, unit: _Unit) -> list[InheritedValue]:
        """The value of the nearest enclosing object that the rule's ancestor_path selects and that holds the key, its
        leaves classed as a unit's own would be."""
        assert rule.ancestor_path
        if (rule.ancestor_path, rule.key) not in self.givers:
            self.givers[rule.ancestor_path, rule.key] = {
                _join(match.location)
                for match in JSONPATH.finditer(rule.ancestor_path, self.document)
                if isinstance(match.value, dict) and match.value.get(rule.key) is not None
            }
        givers = self.givers[rule.ancestor_path, rule.key]
        pointer = unit.pointer
        while pointer:
            pointer = pointer.rpartition("/")[0]
            if pointer in givers:
                key = escape(rule.key)
                given = resolve(self.document, f"{pointer}/{key}")
                return [
                    InheritedValue(
                        source=f"{self.name}#{pointer}", path=leaf.path, leaf_class=leaf.leaf_class, value=leaf.value
                    )
                    for leaf in self.read_leaves(given, rule.key, f"/{key}")
                ]
        return []

    def read_leaves(self, node: JsonValue, key: str, path: str) -> list[_Leaf]:
        """The leaves of a value outside every unit, as visit would class them inside one."""
        if isinstance(node, dict) and node:
            return [
                leaf for name, item in node.items() for leaf in self.read_leaves(item, name, f"{path}/{escape(name)}")
            ]
        if isinstance(node, list) and node:
            return [leaf for index, item in enumerate(node) for leaf in self.read_leaves(item, key, f"{path}/{index}")]
        value: Leaf = (
            str(node)
            if isinstance(node, NonJsonText)
            else ()
            if isinstance(node, list)
            else {}
            if isinstance(node, dict)
            else node
        )
        return [_Leaf(path, self.classify(key, value), value)]

    def inherit(self, rule: InheritedContext, unit: _Unit, ancestor: _Unit) -> list[InheritedValue]:
        """The ancestor's list that applies to the unit. A unit overrides an ancestor's item by declaring one with
        the same values at the rule's identity keys."""
        own, shared = resolve(self.document, unit.pointer), resolve(self.document, ancestor.pointer)
        own_items = own.get(rule.key) if isinstance(own, dict) else None
        shared_items = shared.get(rule.key) if isinstance(shared, dict) else None
        declared = {
            self.read_identity_values(item, rule.identity)
            for item in (own_items if isinstance(own_items, list) else ())
        }
        overridden = [
            f"/{escape(rule.key)}/{index}"
            for index, item in enumerate(shared_items if isinstance(shared_items, list) else ())
            if (identity := self.read_identity_values(item, rule.identity)) is not None and identity in declared
        ]
        return [
            InheritedValue(source=self.identify(ancestor), path=leaf.path, leaf_class=leaf.leaf_class, value=leaf.value)
            for leaf in ancestor.leaves
            if leaf.path.partition("/")[2].partition("/")[0] == escape(rule.key)
            and not any(leaf.path == prefix or leaf.path.startswith(prefix + "/") for prefix in overridden)
        ]

    def read_identity_values(self, item: JsonValue, keys: tuple[str, ...]) -> tuple[str, ...] | None:
        """The strings an item holds at the identity keys, local references followed; None when it lacks one, or when a
        chain of them ends at one that does not resolve."""
        chain = follow_references(self.document, item)
        if chain is None or not isinstance(chain[1], dict):
            return None
        item = chain[1]
        if isinstance(ref := item.get("$ref"), str) and ref.startswith("#"):
            return None
        values = tuple(item.get(key) for key in keys)
        return (
            tuple(value for value in values if isinstance(value, str))
            if keys and all(isinstance(value, str) for value in values)
            else None
        )

    def record(self, unit: _Unit) -> UnitRecord:
        unit_id = self.identify(unit)
        parent = self.identify(unit.parent) if unit.parent else None
        children = tuple(self.identify(child) for child in unit.children)
        structural = [Edge(type="parent", source=unit_id, target=parent)] if parent else []
        structural += [Edge(type="child", source=unit_id, target=child) for child in children]
        return UnitRecord(
            id=unit_id,
            type=unit.kind,
            display_name=unit.display_name,
            version=self.read_version(),
            parent=parent,
            children=children,
            filterable={leaf.path: leaf.value for leaf in unit.leaves if leaf.leaf_class == "F"},
            text={leaf.path: str(leaf.value) for leaf in unit.leaves if leaf.leaf_class == "T"},
            other={leaf.path: leaf.value for leaf in unit.leaves if leaf.leaf_class == "V"},
            inherited=self.list_inherited(unit),
            edges=(*structural, *unit.edges),
            size=unit.size,
            position=None,
        )

    def read_version(self) -> str:
        """The version the document states where the mapping says; empty when the mapping checks none."""
        version = self.mapping.version
        found = JSONPATH.findall(version.path, self.document) if version else []
        return found[0] if found and isinstance(found[0], str) else json.dumps(found[0]) if found else ""


def _join(parts: Sequence[str | int]) -> str:
    return "".join(f"/{escape(str(part))}" for part in parts)


def _write_name(naming: UnitName, value: JsonValue) -> str | None:
    """The text a value is looked up by, its prefix cut. A position is a whole number; the others are text or one."""
    if isinstance(value, bool) or not isinstance(value, str | int):
        return None
    if isinstance(naming.by, ListPosition) and not isinstance(value, int):
        return None
    text = str(value)
    return text[len(naming.prefix) :] if text.startswith(naming.prefix) else None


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
