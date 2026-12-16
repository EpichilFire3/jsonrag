"""Metaschemas, read from the downloaded files (`download_metaschemas`), the product's own or a local file and never from
the network."""

import json
from collections.abc import Iterator
from functools import cached_property
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urldefrag, urljoin, urlsplit

from attrs import evolve
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from jsonschema.validators import validator_for
from jsonschema_specifications import REGISTRY
from pydantic import JsonValue
from referencing import Registry, Resource, Specification
from referencing.exceptions import Unresolvable
from referencing.jsonschema import DRAFT202012, Schema, specification_with

from jsonrag.metaschema_files import BY_ID, COMMAND, FILES, metaschema_directory, read_needed, read_state

# The schemas the product wrote itself, which hold no third party's text.
_OWN = Path(__file__).with_name("metaschemas")


class MetaschemaError(ValueError):
    """The name is neither a known $id nor a readable local JSON Schema."""


class Known(NamedTuple):
    """The product's own metaschemas and the downloaded files in use, by $id (id in draft 4, an empty fragment left
    off), and the registry that resolves them."""

    schemas: dict[str, dict[str, JsonValue]]
    registry: Registry[Schema]


_complete: dict[Path, Known] = {}


def _read_known() -> Known:
    """Kept for the life of the process only when every downloaded file was read: a missing or changed one is read
    again on the next call, so a process that met it works after `COMMAND` has run."""
    directory = metaschema_directory()
    if directory in _complete:
        return _complete[directory]
    schemas = [json.loads(path.read_bytes()) for path in sorted(_OWN.glob("*.json"))]
    usable = [each for each in FILES if not read_state(directory, each)]
    schemas += [json.loads((directory / each.name).read_bytes()) for each in usable]
    by_id = {(schema.get("$id") or schema["id"]).removesuffix("#"): schema for schema in schemas}
    known = Known(by_id, REGISTRY.with_resources((uri, read_resource(schema)) for uri, schema in by_id.items()))
    if len(usable) == len(FILES):
        _complete[directory] = known
    return known


def load_known() -> dict[str, dict[str, JsonValue]]:
    """Every known metaschema that can be used by its $id: the product's own, and each downloaded file whose sha256 is
    the pinned one. A missing or changed file is not here."""
    return _read_known().schemas


def check_downloaded(name: str) -> None:
    """Raise MetaschemaError naming the metaschema and the command unless every file the metaschema with this $id needs
    is in the directory with its pinned sha256: the files it refers to count, the dialect of its component schemas too."""
    entry = BY_ID.get(name.removesuffix("#"))
    directory = metaschema_directory()
    for each in read_needed(entry) if entry else ():
        if state := read_state(directory, each):
            raise MetaschemaError(
                f"the metaschema {name} needs {each.name} ({each.url}), which {state} in {directory}: run `{COMMAND}`"
            )


def load_metaschema(name: str, directory: Path) -> dict[str, JsonValue]:
    """The known metaschema with this $id, else the file of this name, relative to directory, which remembers where it
    was read from (`Metaschema`). Raises MetaschemaError for a known $id whose files are not all downloaded."""
    check_downloaded(name)
    known = load_known()
    if schema := known.get(name.removesuffix("#")):
        return schema
    try:
        text = (directory / name).read_bytes()
    except (OSError, ValueError) as error:  # ValueError: a null byte in the name
        raise MetaschemaError(
            f"{name!r} is neither a readable local file nor the $id of a known metaschema: "
            + ", ".join([*BY_ID, *known.keys() - BY_ID.keys()])
        ) from error
    try:
        schema = json.loads(text)
    except ValueError as error:
        raise MetaschemaError(f"{name!r} is not JSON: {error}") from error
    except RecursionError as error:
        raise MetaschemaError(f"{name!r} is nested deeper than the recursion limit") from error
    if not isinstance(schema, dict):
        raise MetaschemaError(f"{name!r} does not hold a JSON object")
    return Metaschema(schema, name, directory)


def read_specification(dialect: str | None) -> Specification[Schema]:
    """The specification of a dialect; a dialect that is no draft of JSON Schema is read as 2020-12, which the
    known metaschemas build on."""
    return specification_with(dialect, default=DRAFT202012) if dialect else DRAFT202012


def read_resource(schema: dict[str, JsonValue], dialect: str | None = None) -> Resource[Schema]:
    """The schema as a resource, read under its own `$schema` and else under `dialect`. referencing lists a list under
    dependencies (property names) as a subresource and fails on it, and on any other subschema that is not an object
    or a boolean."""
    own = schema.get("$schema", "")
    specification = read_specification(dialect).detect(schema) if isinstance(own, str) else read_specification(dialect)
    subresources_of = specification.subresources_of
    return evolve(
        specification,
        subresources_of=lambda contents: (each for each in subresources_of(contents) if isinstance(each, dict | bool)),
    ).create_resource(schema)


def known_registry() -> Registry[Schema]:
    """The drafts and the known metaschemas by $id. Nothing is retrieved: a local file is read by the reference walk."""
    return _read_known().registry


class Frame(NamedTuple):
    """Where a schema sits for the references inside it: the base URI they resolve against, the file it is in (a path
    from the metaschema's directory, which a reference to a file is read from) and the dialect that file is read under."""

    base: str
    file: str
    dialect: str | None

    def enter(self, schema: dict[str, JsonValue]) -> "Frame":
        """The frame inside the schema: its own `$schema` replaces the dialect and its `$id` (`id` before draft 6) is
        joined to the base. A relative one also moves the file, since it is relative to where the file was read from."""
        own = schema.get("$schema")
        dialect = own if isinstance(own, str) else self.dialect
        identifier = (
            read_resource(schema, dialect).id() if isinstance(schema.get("$id", schema.get("id")), str) else None
        )
        if not identifier:
            return Frame(self.base, self.file, dialect)
        is_relative = not urlsplit(identifier).scheme
        return Frame(
            urljoin(self.base, identifier), urljoin(self.file, identifier) if is_relative else self.file, dialect
        )


class Reading(NamedTuple):
    """What reading a local metaschema's references found: a registry that resolves them, and every local file by its
    path from the directory, the metaschema itself included, with the path of each by the URI references reach it at."""

    registry: Registry[Schema]
    files: dict[str, dict[str, JsonValue]]
    root: Frame
    paths: dict[str, str]


class Metaschema(dict[str, JsonValue]):
    """A metaschema read from a local file, and where it was read from, so that the files it references are found at
    build as they were at codegen."""

    def __init__(self, schema: dict[str, JsonValue], name: str, directory: Path) -> None:
        super().__init__(schema)
        self.name, self.directory = name, directory

    @cached_property
    def reading(self) -> Reading:
        return read_references(self.name, self, self.directory)


_DRAFT_3 = "http://json-schema.org/draft-03/schema"


def _refuse_draft_3(schema: dict[str, JsonValue]) -> None:
    """Raise MetaschemaError when the file declares JSON Schema draft 3 anywhere in it, an embedded schema included: the
    walk lacks its schema-holding keywords."""
    pending: list[JsonValue] = [schema]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            dialect = node.get("$schema")
            if isinstance(dialect, str) and dialect.removesuffix("#") == _DRAFT_3:
                raise MetaschemaError(
                    f"declares the JSON Schema draft 3 dialect {dialect!r}, which codegen does not accept"
                )
            pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)


def _check_dialect(schema: dict[str, JsonValue], registry: Registry[Schema], inherited: str | None = None) -> None:
    """Raise a jsonschema error when schema is not a valid JSON Schema under the dialect it declares, or else under the
    one of the file that references it."""
    dialect = schema.get("$schema", inherited)
    if dialect is None:
        Draft202012Validator.check_schema(schema)
    elif not isinstance(dialect, str):
        raise ValueError(f"$schema is not a string: {dialect!r}")
    elif (draft := validator_for({"$schema": dialect}, default=None)) is not None:  # pyright: ignore[reportArgumentType] - None is accepted
        draft.check_schema(schema)
    elif meta := load_known().get(dialect.removesuffix("#")):
        for error in Draft202012Validator(meta, registry=registry).iter_errors(schema):
            raise error
    else:
        check_downloaded(dialect)
        raise ValueError(
            f"$schema {dialect!r} is neither a draft this product checks nor a known metaschema: "
            + ", ".join(load_known())
        )


# The keywords of every draft that hold a subschema, a list of them or a map of them. Anything else is data or an
# unknown keyword, and a $ref there is not a reference; a $ref into it is followed when it is made.
IN_VALUE_OR_LIST = (
    "additionalItems",
    "additionalProperties",
    "allOf",
    "anyOf",
    "contains",
    "contentSchema",
    "else",
    "if",
    "items",
    "not",
    "oneOf",
    "prefixItems",
    "propertyNames",
    "then",
    "unevaluatedItems",
    "unevaluatedProperties",
)
DEFINITIONS = ("$defs", "definitions")
IN_MAP = (*DEFINITIONS, "dependencies", "dependentSchemas", "patternProperties", "properties")
REFERENCES = ("$ref", "$dynamicRef", "$recursiveRef")


def _subschemas(schema: dict[str, JsonValue]) -> Iterator[dict[str, JsonValue]]:
    """The schema's subschemas by keyword. A list under dependencies holds property names, not a schema."""
    for key in IN_VALUE_OR_LIST:
        value = schema.get(key)
        if isinstance(value, dict):
            yield value
        elif isinstance(value, list):
            yield from (each for each in value if isinstance(each, dict))
    for key in IN_MAP:
        value = schema.get(key)
        if isinstance(value, dict):
            yield from (each for each in value.values() if isinstance(each, dict))


def open_registry(schema: dict[str, JsonValue], name: str = "") -> tuple[Frame, Registry[Schema]]:
    """The frame of a metaschema's root, from its `$id`, and the known registry with the metaschema added at it."""
    root = Frame("", name, None).enter(schema)
    return root, known_registry().with_resource(root.base, read_resource(schema))


def read_registry(schema: dict[str, JsonValue]) -> tuple[Frame, Registry[Schema]]:
    """The root frame and the registry that resolve the references of a metaschema: what reading a local one found,
    and for a known one the known registry."""
    if isinstance(schema, Metaschema):
        return schema.reading.root, schema.reading.registry
    return open_registry(schema)


def read_references(name: str, schema: dict[str, JsonValue], directory: Path) -> Reading:
    """The registry that resolves every reference of a local metaschema, and the files it reads. Raises MetaschemaError
    for the first reference that is neither a known $id nor a readable local file.

    A reference resolves against the base URI of the schema that holds it (the `$id` of the file, else the empty
    base), and a reference to a file is read from the path that same reference gives from the referencing file
    (RFC 3986, 5.1.3): the two differ when a file states an absolute `$id`, as CycloneDX's do. A file that declares no
    dialect is read under the dialect of the file that references it, and one that declares no `$id` takes the URI it
    was reached at as the base of its own references. Every local file reached is walked too, and so is every target of
    a reference, wherever it sits in its file.
    """
    root, registry = open_registry(schema, name)
    trusted = {uri.removesuffix("#") for uri in REGISTRY} | set(load_known())
    files = {name: schema}
    paths = {root.base: name}
    frames = {root.base: root}
    roots = {id(schema)}
    seen: set[tuple[str, str]] = set()
    pending = [(schema, root)]

    def resolve(reference: str, frame: Frame) -> Schema:
        nonlocal registry
        try:
            return registry.resolver(base_uri=frame.base).lookup(reference).contents
        except Unresolvable as error:
            uri = urldefrag(urljoin(frame.base, reference)).url
            path = urldefrag(reference).url
            if (
                type(error) is not Unresolvable or not path or urlsplit(path).scheme
            ):  # a missing resource, not a missing part of one
                raise
            file = urljoin(frame.file, path)
            reached = load_metaschema(file, directory)
            try:
                _refuse_draft_3(reached)
                _check_dialect(reached, registry, frame.dialect)
            except MetaschemaError as failure:  # before ValueError, which it is
                raise MetaschemaError(f"{file!r} {failure}") from failure
            except (SchemaError, ValidationError) as failure:
                raise MetaschemaError(
                    f"{file!r} is not a valid JSON Schema at {failure.json_path}: {failure.message}"
                ) from failure
            except ValueError as failure:
                raise MetaschemaError(f"{file!r} is not a valid JSON Schema: {failure}") from failure
            except RecursionError as failure:
                raise MetaschemaError(f"{file!r} is nested deeper than the recursion limit") from failure
            registry = registry.with_resource(uri, read_resource(reached, frame.dialect))
            files[file] = reached
            paths[uri] = file
            roots.add(id(reached))
            inside = Frame("", file, frame.dialect).enter(reached)
            frames[uri] = inside if inside.base else inside._replace(base=uri)
            return registry.resolver(base_uri=frame.base).lookup(reference).contents

    while pending:
        node, frame = pending.pop()
        if id(node) not in roots:
            frame = frame.enter(node)
        for key in REFERENCES:
            reference = node.get(key)
            if not isinstance(reference, str):
                continue
            try:
                contents = resolve(reference, frame)
            except Unresolvable as error:
                try:
                    check_downloaded(urldefrag(urljoin(frame.base, reference)).url)
                except MetaschemaError as failure:
                    raise MetaschemaError(f"references {reference!r}, which does not resolve: {failure}") from failure
                where = (
                    "inside the file" if reference.startswith("#") else "neither a known $id nor a readable local file"
                )
                raise MetaschemaError(f"references {reference!r}, which does not resolve: {where}") from error
            except MetaschemaError as error:
                raise MetaschemaError(f"references {reference!r}, which does not resolve: {error}") from error
            except (TypeError, ValueError) as error:  # referencing lets these out of a pointer that steps through a
                # boolean or number or into a list by a word, and urllib out of a malformed URL
                message = f"references {reference!r}, which does not resolve: it is not a location in a schema"
                raise MetaschemaError(message) from error
            target, fragment = urldefrag(urljoin(frame.base, reference))
            if (target, fragment) not in seen and target.removesuffix("#") not in trusted:
                seen.add((target, fragment))
                if isinstance(contents, dict):
                    pending.append((contents, frames.get(target, Frame(target, frame.file, frame.dialect))))
        pending.extend((sub, frame) for sub in _subschemas(node))
    return Reading(registry, files, root, paths)


def check_local_metaschema(name: str, schema: dict[str, JsonValue], directory: Path) -> None:
    """Raise MetaschemaError unless a local metaschema is a valid JSON Schema, and every $ref in it resolves.

    A known metaschema is ours, so it is not checked. Nothing is fetched: only a known $id or a file under
    directory resolves. A reference to another local file reads it, so one that does not parse fails here too.
    """
    if name.removesuffix("#") in load_known():
        return
    registry = known_registry()
    try:
        _refuse_draft_3(schema)
        _check_dialect(schema, registry)
        read_references(name, schema, directory)
    except (SchemaError, ValidationError) as error:
        raise MetaschemaError(f"{name!r} is not a valid JSON Schema at {error.json_path}: {error.message}") from error
    except MetaschemaError as error:  # before ValueError, which it is
        raise MetaschemaError(f"{name!r} {error}") from error
    except ValueError as error:
        raise MetaschemaError(f"{name!r} is not a valid JSON Schema: {error}") from error
    except RecursionError as error:
        raise MetaschemaError(f"{name!r} is nested deeper than the recursion limit") from error
