"""The places of a document's values: where the metaschema declares each one.

A place is the schema that declares a value, and its address is `<owner>.<key>`: the owner is the named definition
that declares the key, as in `component.type`; for a key of an unnamed object it is the nearest named definition
around it followed by the keys down to the object (`component.evidence.identity.field`), and from the root it starts
with `$` (`$.specVersion`). Two definitions with one name in different files get the file's name in front. A value has
the datatypes of every schema it satisfies at its place, and none where the metaschema declares nothing.
"""

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import NamedTuple, cast
from urllib.parse import urldefrag, urljoin, urlsplit

from jsonschema import Draft202012Validator
from jsonschema.validators import validator_for
from pydantic import JsonValue
from referencing.exceptions import Unresolvable
from referencing.jsonschema import DRAFT3, DRAFT4, DRAFT6, DRAFT7

from jsonrag.mapping import ComponentSchemas
from jsonrag.metaschema import (
    DEFINITIONS,
    IN_MAP,
    IN_VALUE_OR_LIST,
    REFERENCES,
    Frame,
    Metaschema,
    load_known,
    read_registry,
    read_specification,
)
from jsonrag.metaschema_validator import Via
from jsonrag.pointers import escape, read_pointer, resolve, unescape

SchemaDict = dict[str, JsonValue]
_LEGACY = (DRAFT3, DRAFT4, DRAFT6, DRAFT7)  # whose `$ref` hides its siblings
_OPEN = ("additionalProperties", "unevaluatedProperties")  # the schemas of keys no property names


class Placed(NamedTuple):
    """The addresses of the places a value is at, the datatypes those places declare, and the long name of each address
    (`names`, one for each address in the same order)."""

    addresses: tuple[str, ...]
    datatypes: tuple[str, ...]
    names: tuple[str, ...] = ()


class Tell(NamedTuple):
    """A key a schema constrains to one string, the string, and the name of the definition that does: its definition
    name, else its `title` (empty when it has neither)."""

    key: str
    value: str
    definition: str


class Shape(NamedTuple):
    """What the metaschema makes of an object or a list: the list, name map or sibling keys it is a member of (`place`,
    empty for none), those sibling keys (declared alike, as `get` and `post` declare an operation), the owner of the
    first schema that declares properties for it (`form`), the definitions it is checked against and the constants it
    holds that tell it from a node of another definition (`tells`)."""

    place: str
    siblings: tuple[str, ...]
    form: str
    definitions: tuple[str, ...]
    tells: tuple[Tell, ...] = ()


class Constant(NamedTuple):
    """A string a metaschema constrains a root key to: by one constant, or by an enum."""

    key: str
    values: tuple[str, ...]
    is_const: bool


class Keywords(NamedTuple):
    """The keys the metaschema declares closed (an enum, a constant or a boolean) and the keys it declares as name
    maps (values declared, no names), the addresses of the closed places and those of the datetime places."""

    filters: tuple[str, ...]
    name_maps: tuple[str, ...]
    closed: tuple[str, ...]
    datetime: tuple[str, ...]


class Way(NamedTuple):
    """How the walk got to a schema: the names a long name is written from, and the definitions entered since the
    unit's root, which a path that re-enters one restarts from."""

    trail: tuple[str, ...]
    entered: tuple[str, ...]


_NO_WAY = Way((), ())


class _Context(NamedTuple):
    """A schema a value is checked against, the frame inside it and the owner of the keys it declares."""

    schema: SchemaDict
    frame: Frame
    owner: str
    scope: tuple[str, ...]  # the bases of the resources entered on the way, outermost first: where $dynamicRef looks
    way: Way


class _Target(NamedTuple):
    """What a reference names: the schema, the URI of its resource and the name of the definition it is."""

    contents: SchemaDict
    uri: str
    name: str


def _read_json_type(value: JsonValue) -> str:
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


def _read_declared_types(schema: SchemaDict) -> list[str]:
    """The JSON types a schema states: its type, else those of its constant or of its enum."""
    declared = schema.get("type")
    if isinstance(declared, str):
        return [declared]
    if isinstance(declared, list):
        return [name for name in declared if isinstance(name, str)]
    if "const" in schema:
        return [_read_json_type(schema["const"])]
    values = schema.get("enum")
    return list(dict.fromkeys(map(_read_json_type, values))) if isinstance(values, list) else []


def _read_branches(schema: SchemaDict, key: str) -> list[SchemaDict]:
    value = schema.get(key)
    return [each for each in value if isinstance(each, dict)] if isinstance(value, list) else []


class _Placer:
    """The walk that gives every value of one document its places."""

    def __init__(self, metaschema: Mapping[str, JsonValue], unit_types: Mapping[str, str] | None = None) -> None:
        self.root, self.registry = read_registry(metaschema if isinstance(metaschema, Metaschema) else dict(metaschema))
        self.top = _Context(dict(metaschema), self.root, "$", (self.root.base,), Way(("$",), ()))
        self.unit_types = unit_types or {}
        files = list(metaschema.reading.files.values()) if isinstance(metaschema, Metaschema) else [dict(metaschema)]
        self.paths = metaschema.reading.paths if isinstance(metaschema, Metaschema) else {}
        names = Counter(
            name
            for file in files
            for key in DEFINITIONS
            if isinstance(defined := file.get(key), dict)
            for name in defined
        )
        self.collisions = {name for name, count in names.items() if count > 1}
        self.placed: dict[str, Placed] = {}
        self.overrides: dict[str, _Context] = {}
        self.reached: set[str] = set()
        self.interned: dict[Placed, Placed] = {}
        self.valid: dict[tuple[int, int], bool] = {}
        self.targets: dict[tuple[str, str], _Target | None] = {}

    def make(
        self, schema: SchemaDict, outside: Frame, owner: str, scope: tuple[str, ...], way: Way = _NO_WAY
    ) -> _Context:
        inside = outside.enter(schema)
        return _Context(schema, inside, owner, scope if inside.base in scope else (*scope, inside.base), way)

    def visit(
        self, node: JsonValue, pointer: str, contexts: list[_Context], declared: tuple[tuple[str, str], ...]
    ) -> None:
        """`declared` holds the (address, long name) of each property that declares the node."""
        if pointer in self.overrides:
            contexts = [self.overrides[pointer]]
            self.reached.add(pointer)
        if (unit_type := self.unit_types.get(pointer)) is not None:
            contexts = [each._replace(way=Way((unit_type,), ())) for each in contexts]
        effective = self.expand(contexts, node)
        self.note(pointer, node, effective)
        datatypes = tuple(dict.fromkeys(name for each in effective for name in _read_declared_types(each.schema)))
        if declared or datatypes:
            placed = Placed(tuple(a for a, _ in declared), datatypes, tuple(n for _, n in declared))
            self.placed[pointer] = self.interned.setdefault(placed, placed)
        if isinstance(node, dict):
            for key, value in node.items():
                found, members = self.find_members(effective, key)
                if found or members:
                    self.visit(value, f"{pointer}/{escape(key)}", found, members)
        elif isinstance(node, list):
            for index, item in enumerate(node):
                self.visit(item, f"{pointer}/{index}", self.find_items(effective, index), declared)

    def note(self, pointer: str, node: JsonValue, effective: list[_Context]) -> None:
        """Called at every node the walk settles, with the schemas it is checked against."""

    def reach(self, start: _Context) -> list[_Context]:
        """The start and every schema it names or composes, by references, allOf, anyOf and oneOf, with no node to
        choose a branch by."""
        found: list[_Context] = []
        seen: set[int] = set()
        pending = [start]
        while pending:
            each = pending.pop()
            if id(each.schema) in seen:
                continue
            seen.add(id(each.schema))
            found.append(each)
            pending += [
                target
                for key in REFERENCES
                if isinstance(each.schema.get(key), str) and (target := self.follow(each, key))
            ]
            pending += [
                self.make(sub, each.frame, each.owner, each.scope)
                for word in ("allOf", "anyOf", "oneOf")
                for sub in _read_branches(each.schema, word)
            ]
        return found

    def read_keywords(self) -> Keywords:
        filters: set[str] = set()
        name_maps: set[str] = set()
        closed: set[str] = set()
        datetimes: set[str] = set()
        seen: set[tuple[int, str]] = set()
        pending = [self.top]
        while pending:
            for each in self.reach(pending.pop()):
                if (id(each.schema), each.owner) in seen:
                    continue
                seen.add((id(each.schema), each.owner))
                schema = each.schema
                for key, sub in (
                    schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
                ).items():
                    if not isinstance(sub, dict):
                        continue
                    address = f"{each.owner}.{key}"
                    context = self.make(sub, each.frame, address, each.scope)
                    reached = self.reach(context)
                    shapes = [one.schema for one in reached]
                    if any(_is_closed(shape) for shape in shapes):
                        filters.add(key)
                        closed.add(address)
                    if any(_is_datetime(shape) for shape in shapes) or any(
                        isinstance(items := one.schema.get("items"), dict)
                        and any(
                            _is_datetime(item.schema)
                            for item in self.reach(self.make(items, one.frame, address, one.scope))
                        )
                        for one in reached
                    ):
                        datetimes.add(address)
                    if any(_is_name_map(shape) for shape in shapes):
                        name_maps.add(key)
                    pending.append(context)
                patterns = schema.get("patternProperties")
                pending += [
                    self.make(sub, each.frame, f"{each.owner}.*", each.scope)
                    for sub in [
                        schema.get("additionalProperties"),
                        schema.get("unevaluatedProperties"),
                        *(patterns.values() if isinstance(patterns, dict) else ()),
                    ]
                    if isinstance(sub, dict)
                ]
                if isinstance(items := schema.get("items"), dict):
                    pending.append(self.make(items, each.frame, each.owner, each.scope))
        return Keywords(
            tuple(sorted(filters)), tuple(sorted(name_maps)), tuple(sorted(closed)), tuple(sorted(datetimes))
        )

    def read_constants(self, document: dict[str, JsonValue]) -> list[Constant]:
        found: dict[str, Constant] = {}
        for each in self.expand([self.top], document):
            properties = each.schema.get("properties")
            for key, sub in (properties if isinstance(properties, dict) else {}).items():
                value = document.get(key)
                if key in found or not isinstance(sub, dict) or not isinstance(value, str):
                    continue
                for one in self.expand([self.make(sub, each.frame, each.owner, each.scope)], value):
                    const, values = one.schema.get("const"), one.schema.get("enum")
                    if isinstance(const, str):
                        found[key] = Constant(key, (const,), True)
                    elif isinstance(values, list) and values and all(isinstance(item, str) for item in values):
                        found.setdefault(key, Constant(key, tuple(values), False))
        return list(found.values())

    def read_place(self, schema_path: Iterable[object]) -> str:
        """The address of the place a keyword of the metaschema applies to, from the schema path of its failure: the
        walk of `visit` down the path instead of down a document."""
        here, keyed = self.top, ""
        for token in schema_path:
            schema = here.schema
            if isinstance(token, Via):
                word = next((word for word in REFERENCES if schema.get(word) == token), "")
                here = (word and self.follow(here, word)) or here
            elif keyed:
                members = schema[keyed]
                sub = (
                    members.get(str(token))
                    if isinstance(members, dict)
                    else members[token]
                    if isinstance(members, list) and isinstance(token, int)
                    else None
                )
                if not isinstance(sub, dict):
                    break
                owner = {"properties": f"{here.owner}.{token}", "patternProperties": f"{here.owner}.*"}.get(
                    keyed, here.owner
                )
                here, keyed = self.make(sub, here.frame, owner, here.scope), ""
            elif token in IN_MAP or isinstance(schema.get(str(token)), list) and token in IN_VALUE_OR_LIST:
                keyed = str(token)
            elif token in IN_VALUE_OR_LIST and isinstance(sub := schema.get(str(token)), dict):
                owner = f"{here.owner}.*" if token in _OPEN else here.owner
                here = self.make(sub, here.frame, owner, here.scope)
        return here.owner

    def find_members(self, effective: list[_Context], key: str) -> tuple[list[_Context], tuple[tuple[str, str], ...]]:
        """The contexts a member is checked against and the (address, long name) of the properties that declare it."""
        found: list[_Context] = []
        declared: list[tuple[str, str]] = []
        for each in effective:
            schema = each.schema
            properties, patterns = schema.get("properties"), schema.get("patternProperties")
            is_matched = isinstance(properties, dict) and key in properties
            named = Way((*each.way.trail, key), each.way.entered)
            chosen = Way((*each.way.trail, "*"), each.way.entered)  # a key the document chooses is written `*`
            if isinstance(properties, dict) and is_matched:
                declared.append((f"{each.owner}.{key}", ".".join(named.trail)))
                if isinstance(properties[key], dict):
                    found.append(self.make(properties[key], each.frame, f"{each.owner}.{key}", each.scope, named))
            for pattern, sub in patterns.items() if isinstance(patterns, dict) else ():
                if isinstance(sub, dict) and re.search(pattern, key):
                    is_matched = True
                    found.append(self.make(sub, each.frame, f"{each.owner}.*", each.scope, chosen))
            other = schema.get("additionalProperties")
            if not is_matched and isinstance(other, dict):
                found.append(self.make(other, each.frame, f"{each.owner}.*", each.scope, chosen))
        return found, tuple(dict.fromkeys(declared))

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
                found.append(self.make(sub, each.frame, each.owner, each.scope, each.way))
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
            following = [self.follow(each, key) for key in REFERENCES if isinstance(schema.get(key), str)]
            pending.extend(reversed([target for target in following if target is not None]))
            if is_hidden:
                continue
            branches = [
                self.make(sub, frame, each.owner, each.scope, each.way) for sub in _read_branches(schema, "allOf")
            ]
            for word in ("anyOf", "oneOf"):
                options = [
                    self.make(sub, frame, each.owner, each.scope, each.way) for sub in _read_branches(schema, word)
                ]
                branches += self.choose(node, options)
            condition = schema.get("if")
            if isinstance(condition, dict):
                applies = self.holds(node, self.make(condition, frame, each.owner, each.scope))
                chosen = schema.get("then" if applies else "else")
                if isinstance(chosen, dict):
                    branches.append(self.make(chosen, frame, each.owner, each.scope, each.way))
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
                if found is not None and found.contents.get("$dynamicAnchor") == reference[1:]:
                    target = found
                    break
        if target is None:
            return None
        outside = Frame(target.uri, source.frame.file, source.frame.dialect)
        way = source.way
        if target.name in way.entered:
            way = Way((target.name,), way.entered)
        elif target.name:
            way = Way(way.trail, (*way.entered, target.name))
        return self.make(target.contents, outside, target.name or source.owner, source.scope, way)

    def find_target(self, base: str, reference: str) -> _Target | None:
        if (base, reference) not in self.targets:
            try:
                contents = self.registry.resolver(base_uri=base).lookup(reference).contents
            except (Unresolvable, TypeError, ValueError):
                contents = None
            uri, fragment = urldefrag(urljoin(base, reference))
            self.targets[base, reference] = (
                _Target(contents, uri, self.name_definition(uri, fragment)) if isinstance(contents, dict) else None
            )
        return self.targets[base, reference]

    def name_definition(self, uri: str, fragment: str) -> str:
        """The name of the definition a reference names, empty when it names none: the last key of a pointer into
        definitions or $defs, or a whole file by its name without the extension. A name that two files define gets
        the name of the file it sits in, read from the URI only for a resource no file was read for."""
        if not fragment:
            return "$" if uri == self.root.base else Path(urlsplit(uri).path).stem or uri
        pointer = read_pointer(f"#{fragment}") if fragment.startswith("/") else ""
        tokens = [unescape(token) for token in pointer.split("/")[1:]]
        if len(tokens) < 2 or tokens[-2] not in DEFINITIONS:
            return ""
        stem = Path(self.paths.get(uri) or urlsplit(uri).path).stem
        return f"{stem}.{tokens[-1]}" if tokens[-1] in self.collisions and stem else tokens[-1]

    def choose(self, node: JsonValue, options: list[_Context]) -> list[_Context]:
        """The branches of an anyOf or oneOf the node satisfies. The document is valid, so a lone branch holds and a
        branch that the node's type, constant, required keys or keys rule out does not; the validator is asked only
        when more than one branch is left."""
        if len(options) <= 1:
            return options
        left = [each for each in options if self.can_satisfy(node, each.schema, each.frame, 4)]
        return left if len(left) == 1 else [each for each in left or options if self.holds(node, each)]

    def can_satisfy(self, node: JsonValue, schema: SchemaDict, frame: Frame, depth: int) -> bool:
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
            properties, patterns = schema.get("properties") or {}, schema.get("patternProperties") or {}
            if schema.get("additionalProperties") is False and any(
                key not in properties and not any(re.search(pattern, key) for pattern in patterns) for key in node
            ):
                return False
        if depth == 0:
            return True
        if isinstance(schema.get("$ref"), str):
            target = self.find_target(frame.base, str(schema["$ref"]))
            if target is not None and not self.can_satisfy(
                node, target.contents, Frame(target.uri, frame.file, frame.dialect), depth - 1
            ):
                return False
        return all(self.can_satisfy(node, sub, frame, depth - 1) for sub in _read_branches(schema, "allOf"))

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


def _is_closed(schema: SchemaDict) -> bool:
    declared = schema.get("type")
    return (
        "enum" in schema
        or "const" in schema
        or declared == "boolean"
        or isinstance(declared, list)
        and "boolean" in declared
    )


# Fixed sets, never read from a sample: a pattern makes a place a datetime place when it accepts one of the first and
# refuses all of the second. FHIR's `date` accepts "2020", so a bare year is among the dates and a bare number is not;
# base64Binary accepts any four letters or digits, so a four-letter word and a base64 string are among the non-dates.
# A time of day is in neither set and `time` is not a listed format: `retriever` leaves a value that is no date or
# date-time out of the datetime comparisons with a `datetime.not_a_date` diagnostic, so a place of times would only warn.
_DATES = ("2020", "2020-05", "2020-05-03", "2020-05-03T10:15:30Z", "2020-05-03T10:15:30.5+02:00")
_NOT_DATES = ("hello", "word", "aGVsbG8=", "Mitral stenosis", "42", "12345", "3.14", "2024.01", "1.2.3", "v1.0", "a-b")
_DATE_FORMATS = ("date", "date-time")


def _is_datetime(schema: SchemaDict) -> bool:
    if schema.get("format") in _DATE_FORMATS:
        return True
    pattern = schema.get("pattern")
    if not isinstance(pattern, str):
        return False
    try:
        found = re.compile(pattern)
    except re.error:  # an ECMA 262 pattern Python cannot read (`\p{L}`) is not one that is known to accept dates
        return False
    return any(found.search(text) for text in _DATES) and not any(found.search(text) for text in _NOT_DATES)


def _read_title(schema: SchemaDict) -> str:
    title = schema.get("title")
    return title if isinstance(title, str) else ""


def _is_name_map(schema: SchemaDict) -> bool:
    values = schema.get("additionalProperties")
    return not schema.get("properties") and ("patternProperties" in schema or isinstance(values, dict))


class _Shaper(_Placer):
    """The walk that also records the shape of every object and list."""

    def __init__(self, metaschema: Mapping[str, JsonValue]) -> None:
        super().__init__(metaschema)
        self.shapes: dict[str, Shape] = {}
        self.members: dict[str, tuple[str, tuple[str, ...]]] = {}
        self.definitions: dict[int, str] = {}

    def find_target(self, base: str, reference: str) -> _Target | None:
        target = super().find_target(base, reference)
        if target is not None and target.name:
            self.definitions[id(target.contents)] = target.name
        return target

    def note(self, pointer: str, node: JsonValue, effective: list[_Context]) -> None:
        if not isinstance(node, dict | list):
            return
        place, siblings = self.members.pop(pointer, ("", ()))
        form = next((each.owner for each in effective if "properties" in each.schema), "")
        names = tuple(dict.fromkeys(name for each in effective if (name := self.definitions.get(id(each.schema)))))
        tells = (
            tuple(
                dict.fromkeys(
                    Tell(key, sub["const"], self.definitions.get(id(each.schema)) or _read_title(each.schema))
                    for each in effective
                    if isinstance(properties := each.schema.get("properties"), dict)
                    for key, sub in properties.items()
                    if key in node and isinstance(sub, dict) and isinstance(sub.get("const"), str)
                )
            )
            if isinstance(node, dict)
            else ()
        )
        self.shapes[pointer] = Shape(place, siblings, form, names, tells)
        if isinstance(node, list):
            holder = next((each.owner for each in effective if isinstance(each.schema.get("items"), dict)), "")
            self.members |= {f"{pointer}/{index}": (f"{holder}[]" if holder else "", ()) for index in range(len(node))}
            return
        for key in node:
            self.members[f"{pointer}/{escape(key)}"] = self.read_member(effective, key)

    def read_member(self, effective: list[_Context], key: str) -> tuple[str, tuple[str, ...]]:
        """The place a value at this key is a member of, and its sibling keys when they declare it alike."""
        for each in effective:
            properties, patterns = each.schema.get("properties"), each.schema.get("patternProperties")
            if isinstance(properties, dict) and key in properties:
                declared = properties[key]
                reference = declared.get("$ref") if isinstance(declared, dict) else None
                alike = [
                    name
                    for name, sub in properties.items()
                    if isinstance(reference, str) and isinstance(sub, dict) and sub.get("$ref") == reference
                ]
                if len(alike) >= 2:
                    return f"{each.owner}~{reference}", tuple(alike)
            elif isinstance(each.schema.get("additionalProperties"), dict) or any(
                isinstance(sub, dict) and re.search(pattern, key) for pattern, sub in (patterns or {}).items()
            ):
                return f"{each.owner}{{}}", ()
        return "", ()


def read_shapes(metaschema: Mapping[str, JsonValue], document: JsonValue) -> tuple[dict[str, Shape], dict[str, Placed]]:
    """The shape of every object and list of the document by its pointer, and the places of its values."""
    shaper = _Shaper(metaschema)
    shaper.visit(document, "", [shaper.top], ())
    return shaper.shapes, shaper.placed


def read_keywords(metaschema: Mapping[str, JsonValue]) -> Keywords:
    """The closed keys and the name map keys the metaschema declares, in key order."""
    return _Placer(metaschema).read_keywords()


def read_constants(metaschema: Mapping[str, JsonValue], document: dict[str, JsonValue]) -> list[Constant]:
    """The root keys of the document that the metaschema constrains to a constant or an enum of strings."""
    return _Placer(metaschema).read_constants(document)


def read_places(
    metaschema: Mapping[str, JsonValue],
    document: JsonValue,
    components: ComponentSchemas | None,
    roots: Iterable[str],
    unit_types: Mapping[str, str],
) -> dict[str, Placed]:
    """The places of every value of the document by its pointer; a value with none is left out. `roots` are the
    pointers of the component schemas, whose values the dialect that `components` names declares instead of the
    metaschema, when it names one. `unit_types` is the type of the unit at each pointer, which its long names start
    from."""
    placer = _Placer(metaschema, unit_types)
    dialect = load_known().get(components.dialect) if components is not None and components.dialect else None
    if dialect is not None:
        placer.overrides = {
            pointer: placer.make(dialect, Frame("", "", None), "$", (), Way(("$",), ())) for pointer in roots
        }
    placer.visit(document, "", [placer.top], ())
    for pointer, context in placer.overrides.items():
        if pointer not in placer.reached:
            placer.visit(resolve(document, pointer), pointer, [context], ())
    return placer.placed


def make_place_reader(metaschema: Mapping[str, JsonValue]) -> Callable[[Iterable[object]], str]:
    """The reader of the place a failure is at, from the schema path of its error, for a document checked against
    this metaschema: the address `read_places` gives the same place."""
    return _Placer(metaschema).read_place
