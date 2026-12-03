"""The places of a document's values: where the metaschema declares each one.

A place is the schema that declares a value, and its address is `<owner>.<key>`: the owner is the named definition
that declares the key, as in `component.type`; for a key of an unnamed object it is the nearest named definition
around it followed by the keys down to the object (`component.evidence.identity.field`), and from the root it starts
with `$` (`$.specVersion`). Two definitions with one name in different files get the file's name in front. A value has
the datatypes of every schema it satisfies at its place, and none where the metaschema declares nothing.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import NamedTuple, cast
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

from jsonschema import Draft202012Validator
from jsonschema.validators import validator_for
from pydantic import JsonValue
from referencing.exceptions import Unresolvable
from referencing.jsonschema import DRAFT3, DRAFT4, DRAFT6, DRAFT7

from jsonrag.mapping import ComponentSchemas
from jsonrag.metaschema import (
    Frame,
    Metaschema,
    bundled_registry,
    load_bundled,
    read_resource,
    read_specification,
)
from jsonrag.pointers import escape, resolve, unescape

Schema = dict[str, JsonValue]
_REFERENCES = ("$ref", "$dynamicRef", "$recursiveRef")
_DEFINITIONS = ("definitions", "$defs")
_LEGACY = (DRAFT3, DRAFT4, DRAFT6, DRAFT7)  # whose `$ref` hides its siblings


class Placed(NamedTuple):
    """The addresses of the places a value is at and the datatypes those places declare."""

    addresses: tuple[str, ...]
    datatypes: tuple[str, ...]


class _Context(NamedTuple):
    """A schema a value is checked against, the frame inside it and the owner of the keys it declares."""

    schema: Schema
    frame: Frame
    owner: str
    scope: tuple[str, ...]  # the bases of the resources entered on the way, outermost first: where $dynamicRef looks


def _json_type(value: JsonValue) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    return (
        "string"
        if isinstance(value, str)
        else "null"
        if value is None
        else "object"
        if isinstance(value, dict)
        else "array"
    )


def _is_type(node: JsonValue, name: str) -> bool:
    match name:
        case "object":
            return isinstance(node, dict)
        case "array":
            return isinstance(node, list)
        case "string":
            return isinstance(node, str)
        case "boolean":
            return isinstance(node, bool)
        case "null":
            return node is None
        case "integer":
            return isinstance(node, int | float) and not isinstance(node, bool) and node == int(node)
        case "number":
            return isinstance(node, int | float) and not isinstance(node, bool)
    return True


def _declared_types(schema: Schema) -> list[str]:
    """The JSON types a schema states: its type, else those of its constant or of its enum."""
    declared = schema.get("type")
    if isinstance(declared, str):
        return [declared]
    if isinstance(declared, list):
        return [name for name in declared if isinstance(name, str)]
    if "const" in schema:
        return [_json_type(schema["const"])]
    values = schema.get("enum")
    return list(dict.fromkeys(map(_json_type, values))) if isinstance(values, list) else []


def _subschemas(schema: Schema, key: str) -> list[Schema]:
    value = schema.get(key)
    return [each for each in value if isinstance(each, dict)] if isinstance(value, list) else []


class _Placer:
    """The walk that gives every value of one document its places."""

    def __init__(self, metaschema: Mapping[str, JsonValue]) -> None:
        if isinstance(metaschema, Metaschema):
            reading = metaschema.reading
            self.registry, self.root, files = reading.registry, reading.root, list(reading.files.values())
            self.paths = reading.paths
        else:
            self.root = Frame("", "", None).enter(dict(metaschema))
            self.registry = bundled_registry().with_resource(self.root.base, read_resource(dict(metaschema)))
            files = [dict(metaschema)]
            self.paths = {}
        names = Counter(name for file in files for key in _DEFINITIONS for name in _as_dict(file.get(key)))
        self.collisions = {name for name, count in names.items() if count > 1}
        self.placed: dict[str, Placed] = {}
        self.overrides: dict[str, _Context] = {}
        self.reached: set[str] = set()
        self.interned: dict[Placed, Placed] = {}
        self.valid: dict[tuple[int, int], bool] = {}
        self.targets: dict[tuple[str, str], tuple[Schema, str, str] | None] = {}

    def make(self, schema: Schema, outside: Frame, owner: str, scope: tuple[str, ...]) -> _Context:
        inside = outside.enter(schema)
        return _Context(schema, inside, owner, scope if inside.base in scope else (*scope, inside.base))

    def visit(self, node: JsonValue, pointer: str, contexts: list[_Context], addresses: tuple[str, ...]) -> None:
        if pointer in self.overrides:
            contexts = [self.overrides[pointer]]
            self.reached.add(pointer)
        effective = self.expand(contexts, node)
        datatypes = tuple(dict.fromkeys(name for each in effective for name in _declared_types(each.schema)))
        if addresses or datatypes:
            placed = Placed(addresses, datatypes)
            self.placed[pointer] = self.interned.setdefault(placed, placed)
        if isinstance(node, dict):
            for key, value in node.items():
                found, declared = self.find_members(effective, key)
                if found or declared:
                    self.visit(value, f"{pointer}/{escape(key)}", found, declared)
        elif isinstance(node, list):
            for index, item in enumerate(node):
                self.visit(item, f"{pointer}/{index}", self.find_items(effective, index), addresses)

    def find_members(self, effective: list[_Context], key: str) -> tuple[list[_Context], tuple[str, ...]]:
        """The contexts a member is checked against and the addresses of the properties that declare it."""
        found: list[_Context] = []
        addresses: list[str] = []
        for each in effective:
            schema = each.schema
            properties, patterns = _as_dict(schema.get("properties")), _as_dict(schema.get("patternProperties"))
            declared = properties.get(key)
            is_matched = key in properties
            if is_matched:
                addresses.append(f"{each.owner}.{key}")
                if isinstance(declared, dict):
                    found.append(self.make(declared, each.frame, f"{each.owner}.{key}", each.scope))
            for pattern, sub in patterns.items():
                if isinstance(sub, dict) and re.search(pattern, key):
                    is_matched = True
                    found.append(self.make(sub, each.frame, f"{each.owner}.*", each.scope))
            other = schema.get("additionalProperties")
            if not is_matched and isinstance(other, dict):
                found.append(self.make(other, each.frame, f"{each.owner}.*", each.scope))
        return found, tuple(dict.fromkeys(addresses))

    def find_items(self, effective: list[_Context], index: int) -> list[_Context]:
        found: list[_Context] = []
        for each in effective:
            schema = each.schema
            prefix = schema.get("prefixItems")
            items = schema.get("items")
            if isinstance(prefix, list) and index < len(prefix):
                sub = prefix[index]
            elif isinstance(items, list):
                sub = items[index] if index < len(items) else schema.get("additionalItems")
            else:
                sub = items
            if isinstance(sub, dict):
                found.append(self.make(sub, each.frame, each.owner, each.scope))
        return found

    def expand(self, contexts: list[_Context], node: JsonValue) -> list[_Context]:
        """Every schema the node is checked against, through references, allOf, the branches of anyOf and oneOf it
        satisfies and the branch of if that applies."""
        found: dict[tuple[int, str], _Context] = {}
        pending = list(reversed(contexts))
        while pending:
            each = pending.pop()
            if (id(each.schema), each.owner) in found:
                continue
            found[id(each.schema), each.owner] = each
            schema, frame = each.schema, each.frame
            is_hidden = "$ref" in schema and read_specification(frame.dialect).detect(schema) in _LEGACY
            following = [self.follow(each, key) for key in _REFERENCES if isinstance(schema.get(key), str)]
            pending.extend(reversed([target for target in following if target is not None]))
            if is_hidden:
                continue
            branches = [self.make(sub, frame, each.owner, each.scope) for sub in _subschemas(schema, "allOf")]
            for word in ("anyOf", "oneOf"):
                options = [self.make(sub, frame, each.owner, each.scope) for sub in _subschemas(schema, word)]
                branches += self.choose(node, options)
            condition = schema.get("if")
            if isinstance(condition, dict):
                applies = self.holds(node, self.make(condition, frame, each.owner, each.scope))
                chosen = schema.get("then" if applies else "else")
                if isinstance(chosen, dict):
                    branches.append(self.make(chosen, frame, each.owner, each.scope))
            pending.extend(reversed(branches))
        return list(found.values())

    def follow(self, source: _Context, key: str) -> _Context | None:
        """The context a reference names, owned by the definition it names. A reference the registry cannot resolve
        names nothing: validation meets the same one and refuses the document."""
        reference = str(source.schema[key])
        target = self.find_target(source.frame.base, reference)
        if key == "$dynamicRef" and reference.startswith("#") and "/" not in reference:
            # Draft 2020-12: the outermost resource of the way that has the anchor of this name takes the reference.
            for outer in source.scope:
                found = self.find_target(outer, reference)
                if found is not None and found[0].get("$dynamicAnchor") == reference[1:]:
                    target = found
                    break
        if target is None:
            return None
        contents, uri, name = target
        outside = Frame(uri, source.frame.file, source.frame.dialect)
        return self.make(contents, outside, name or source.owner, source.scope)

    def find_target(self, base: str, reference: str) -> tuple[Schema, str, str] | None:
        if (base, reference) not in self.targets:
            try:
                contents = self.registry.resolver(base_uri=base).lookup(reference).contents
            except (Unresolvable, TypeError, ValueError):
                contents = None
            uri, fragment = urldefrag(urljoin(base, reference))
            self.targets[base, reference] = (
                (contents, uri, self.name_definition(uri, fragment)) if isinstance(contents, dict) else None
            )
        return self.targets[base, reference]

    def name_definition(self, uri: str, fragment: str) -> str:
        """The name of the definition a reference names, empty when it names none: the last key of a pointer into
        definitions or $defs, or a whole file by its name without the extension. A name that two files define gets
        the name of the file it sits in, read from the URI only for a resource no file was read for."""
        if not fragment:
            return "$" if uri == self.root.base else Path(urlsplit(uri).path).stem or uri
        tokens = [unescape(unquote(token)) for token in fragment.split("/")[1:]] if fragment.startswith("/") else []
        if len(tokens) < 2 or tokens[-2] not in _DEFINITIONS:
            return ""
        stem = Path(self.paths.get(uri) or urlsplit(uri).path).stem
        return f"{stem}.{tokens[-1]}" if tokens[-1] in self.collisions and stem else tokens[-1]

    def choose(self, node: JsonValue, options: list[_Context]) -> list[_Context]:
        """The branches of an anyOf or oneOf the node satisfies. The document is valid, so a lone branch holds and a
        branch that the node's type, constant, required keys or keys rule out does not; the validator is asked only
        when more than one branch is left."""
        if len(options) <= 1:
            return options
        left = [each for each in options if self.could(node, each.schema, each.frame, 4)]
        return left if len(left) == 1 else [each for each in left or options if self.holds(node, each)]

    def could(self, node: JsonValue, schema: Schema, frame: Frame, depth: int) -> bool:
        """False only when the schema surely rejects the node, judged from the schema's own keywords."""
        declared = schema.get("type")
        names = [declared] if isinstance(declared, str) else declared if isinstance(declared, list) else []
        if names and not any(isinstance(name, str) and _is_type(node, name) for name in names):
            return False
        if "const" in schema and isinstance(schema["const"], str) and node != schema["const"]:
            return False
        values = schema.get("enum")
        if isinstance(values, list) and all(isinstance(value, str) for value in values) and node not in values:
            return False
        if isinstance(node, dict):
            required = schema.get("required")
            if isinstance(required, list) and any(isinstance(name, str) and name not in node for name in required):
                return False
            if schema.get("additionalProperties") is False and self.has_extra_key(node, schema):
                return False
        if depth == 0:
            return True
        if isinstance(schema.get("$ref"), str):
            target = self.find_target(frame.base, str(schema["$ref"]))
            if target is not None and not self.could(
                node, target[0], Frame(target[1], frame.file, frame.dialect), depth - 1
            ):
                return False
        return all(
            self.could(node, sub, frame, depth - 1) for sub in _subschemas(schema, "allOf") if isinstance(sub, dict)
        )

    @staticmethod
    def has_extra_key(node: dict[str, JsonValue], schema: Schema) -> bool:
        properties, patterns = _as_dict(schema.get("properties")), _as_dict(schema.get("patternProperties"))
        return any(key not in properties and not any(re.search(pattern, key) for pattern in patterns) for key in node)

    def holds(self, node: JsonValue, each: _Context) -> bool:
        """Whether the node is valid under the schema, by the validator."""
        key = (id(node), id(each.schema))
        if key not in self.valid:
            dialect = each.frame.dialect
            draft = validator_for({"$schema": dialect}, default=Draft202012Validator) if dialect else None
            validator = (draft or Draft202012Validator)({}, registry=self.registry)
            resolver = self.registry.resolver(base_uri=each.frame.base)
            errors = cast(Draft202012Validator, validator).descend(node, each.schema, resolver=resolver)
            self.valid[key] = next(errors, None) is None
        return self.valid[key]


def _as_dict(value: JsonValue) -> dict[str, JsonValue]:
    return value if isinstance(value, dict) else {}


def read_places(
    metaschema: Mapping[str, JsonValue], document: JsonValue, components: ComponentSchemas | None, roots: Iterable[str]
) -> dict[str, Placed]:
    """The places of every value of the document by its pointer; a value with none is left out. `roots` are the
    pointers of the component schemas, whose values the dialect that `components` names declares instead of the
    metaschema, when it names one."""
    placer = _Placer(metaschema)
    dialect = load_bundled().get(components.dialect) if components is not None and components.dialect else None
    if dialect is not None:
        placer.overrides = {pointer: placer.make(dialect, Frame("", "", None), "$", ()) for pointer in roots}
    placer.visit(document, "", [_Context(dict(metaschema), placer.root, "$", (placer.root.base,))], ())
    for pointer, context in placer.overrides.items():
        if pointer not in placer.reached:
            placer.visit(resolve(document, pointer), pointer, [context], ())
    return placer.placed
