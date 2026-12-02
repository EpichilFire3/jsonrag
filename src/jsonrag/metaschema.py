"""Metaschemas, read from the product's bundled copies or a local file and never from the network."""

import json
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit

from attrs import evolve
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from jsonschema.validators import validator_for
from jsonschema_specifications import REGISTRY
from pydantic import JsonValue
from referencing import Registry, Resource
from referencing.exceptions import Unresolvable
from referencing.jsonschema import DRAFT202012, Schema

_BUNDLED = Path(__file__).with_name("metaschemas")


class MetaschemaError(ValueError):
    """The name is neither a bundled $id nor a readable local JSON Schema."""


@cache
def load_bundled() -> dict[str, dict[str, JsonValue]]:
    """Every bundled metaschema by its $id (id in draft 4), an empty fragment left off."""
    schemas = [json.loads(path.read_bytes()) for path in sorted(_BUNDLED.glob("*.json"))]
    return {(schema.get("$id") or schema["id"]).removesuffix("#"): schema for schema in schemas}


def load_metaschema(name: str, directory: Path) -> dict[str, JsonValue]:
    """The bundled metaschema with this $id, else the file of this name, relative to directory."""
    bundled = load_bundled()
    if schema := bundled.get(name.removesuffix("#")):
        return schema
    try:
        text = (directory / name).read_bytes()
    except (OSError, ValueError) as error:  # ValueError: a null byte in the name
        raise MetaschemaError(
            f"{name!r} is neither a readable local file nor the $id of a bundled metaschema: {', '.join(bundled)}"
        ) from error
    try:
        schema = json.loads(text)
    except ValueError as error:
        raise MetaschemaError(f"{name!r} is not JSON: {error}") from error
    except RecursionError as error:
        raise MetaschemaError(f"{name!r} is nested deeper than the recursion limit") from error
    if not isinstance(schema, dict):
        raise MetaschemaError(f"{name!r} does not hold a JSON object")
    return schema


def _resource(schema: dict[str, JsonValue]) -> Resource[Schema]:
    """The schema as a resource. referencing lists a list under dependencies (property names) as a subresource and
    fails on it, and on any other subschema that is not an object or a boolean."""
    dialect = schema.get("$schema", "")
    specification = DRAFT202012.detect(schema) if isinstance(dialect, str) else DRAFT202012
    subresources_of = specification.subresources_of
    return evolve(
        specification,
        subresources_of=lambda contents: (each for each in subresources_of(contents) if isinstance(each, dict | bool)),
    ).create_resource(schema)


@cache
def bundled_registry() -> Registry[Schema]:
    """The drafts and the bundled metaschemas by $id. Nothing is retrieved: a local file is read by the reference walk."""
    return REGISTRY.with_resources((uri, _resource(schema)) for uri, schema in load_bundled().items())


_DRAFT_3 = "http://json-schema.org/draft-03/schema"


def _refuse_draft_3(schema: dict[str, JsonValue]) -> None:
    """Raise MetaschemaError when the file declares JSON Schema draft 3, whose schema-holding keywords the walk lacks."""
    dialect = schema.get("$schema")
    if isinstance(dialect, str) and dialect.removesuffix("#") == _DRAFT_3:
        raise MetaschemaError(f"declares the JSON Schema draft 3 dialect {dialect!r}, which codegen does not accept")


def _check_dialect(schema: dict[str, JsonValue], registry: Registry[Schema]) -> None:
    """Raise a jsonschema error when schema is not a valid JSON Schema under the dialect it declares."""
    dialect = schema.get("$schema")
    if dialect is None:
        Draft202012Validator.check_schema(schema)
    elif not isinstance(dialect, str):
        raise ValueError(f"$schema is not a string: {dialect!r}")
    elif (draft := validator_for(schema, default=None)) is not None:  # pyright: ignore[reportArgumentType] - None is accepted
        draft.check_schema(schema)
    elif meta := load_bundled().get(dialect.removesuffix("#")):
        for error in Draft202012Validator(meta, registry=registry).iter_errors(schema):
            raise error
    else:
        raise ValueError(
            f"$schema {dialect!r} is neither a draft this product checks nor a bundled metaschema: "
            + ", ".join(load_bundled())
        )


# The keywords of every draft that hold a subschema, a list of them or a map of them. Anything else is data or an
# unknown keyword, and a $ref there is not a reference; a $ref into it is followed when it is made.
_IN_VALUE_OR_LIST = (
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
_IN_MAP = ("$defs", "definitions", "dependencies", "dependentSchemas", "patternProperties", "properties")
_REFERENCES = ("$ref", "$dynamicRef", "$recursiveRef")


def _subschemas(schema: dict[str, JsonValue]) -> Iterator[dict[str, JsonValue]]:
    """The schema's subschemas by keyword. A list under dependencies holds property names, not a schema."""
    for key in _IN_VALUE_OR_LIST:
        value = schema.get(key)
        if isinstance(value, dict):
            yield value
        elif isinstance(value, list):
            yield from (each for each in value if isinstance(each, dict))
    for key in _IN_MAP:
        value = schema.get(key)
        if isinstance(value, dict):
            yield from (each for each in value.values() if isinstance(each, dict))


def _check_references(name: str, schema: dict[str, JsonValue], directory: Path) -> None:
    """Raise MetaschemaError for the first reference that is neither bundled nor a readable local file.

    A relative reference is a path from the file that makes it (RFC 3986, 5.1.3), so it is read from there. Every
    local file reached is walked too, and so is every target of a reference, wherever it sits in its file.
    """
    root = _resource(schema)
    base = urljoin(name, root.id() or "")
    registry = bundled_registry().with_resource(base, root)
    trusted = {uri.removesuffix("#") for uri in REGISTRY} | set(load_bundled())
    seen: set[tuple[str, str]] = set()
    pending = [(schema, base)]

    def resolve(reference: str, base: str) -> Schema:
        nonlocal registry
        try:
            return registry.resolver(base_uri=base).lookup(reference).contents
        except Unresolvable as error:
            uri = urldefrag(urljoin(base, reference)).url
            if type(error) is not Unresolvable or urlsplit(uri).scheme:  # a missing resource, not a missing part of one
                raise
            reached = load_metaschema(uri, directory)
            try:
                _refuse_draft_3(reached)
                _check_dialect(reached, registry)
            except MetaschemaError as failure:  # before ValueError, which it is
                raise MetaschemaError(f"{uri!r} {failure}") from failure
            except (SchemaError, ValidationError) as failure:
                raise MetaschemaError(
                    f"{uri!r} is not a valid JSON Schema at {failure.json_path}: {failure.message}"
                ) from failure
            except ValueError as failure:
                raise MetaschemaError(f"{uri!r} is not a valid JSON Schema: {failure}") from failure
            registry = registry.with_resource(uri, _resource(reached))
            return registry.resolver(base_uri=base).lookup(reference).contents

    while pending:
        node, base = pending.pop()
        if isinstance(node.get("$id", node.get("id")), str):
            base = urljoin(base, _resource(node).id() or "")
        for key in _REFERENCES:
            reference = node.get(key)
            if not isinstance(reference, str):
                continue
            try:
                contents = resolve(reference, base)
            except Unresolvable as error:
                where = "inside the file" if reference.startswith("#") else "neither bundled nor a readable local file"
                raise MetaschemaError(f"references {reference!r}, which does not resolve: {where}") from error
            except MetaschemaError as error:
                raise MetaschemaError(f"references {reference!r}, which does not resolve: {error}") from error
            except (TypeError, ValueError) as error:  # referencing lets these out of a pointer that steps through a
                # boolean or number or into a list by a word, and urllib out of a malformed URL
                message = f"references {reference!r}, which does not resolve: it is not a location in a schema"
                raise MetaschemaError(message) from error
            target, fragment = urldefrag(urljoin(base, reference))
            if (target, fragment) not in seen and target.removesuffix("#") not in trusted:
                seen.add((target, fragment))
                if isinstance(contents, dict):
                    pending.append((contents, target))
        pending.extend((sub, base) for sub in _subschemas(node))


def check_local_metaschema(name: str, schema: dict[str, JsonValue], directory: Path) -> None:
    """Raise MetaschemaError unless a local metaschema is a valid JSON Schema, and every $ref in it resolves.

    A bundled metaschema is ours, so it is not checked. Nothing is fetched: only a bundled $id or a file under
    directory resolves. A reference to another local file reads it, so one that does not parse fails here too.
    """
    if name.removesuffix("#") in load_bundled():
        return
    registry = bundled_registry()
    try:
        _refuse_draft_3(schema)
        _check_dialect(schema, registry)
        _check_references(name, schema, directory)
    except (SchemaError, ValidationError) as error:
        raise MetaschemaError(f"{name!r} is not a valid JSON Schema at {error.json_path}: {error.message}") from error
    except MetaschemaError as error:  # before ValueError, which it is
        raise MetaschemaError(f"{name!r} {error}") from error
    except ValueError as error:
        raise MetaschemaError(f"{name!r} is not a valid JSON Schema: {error}") from error
    except RecursionError as error:
        raise MetaschemaError(f"{name!r} is nested deeper than the recursion limit") from error


def _follow_references(
    registry: Registry[Schema], schema: dict[str, JsonValue], base: str
) -> Iterator[tuple[dict[str, JsonValue], str]]:
    """The schema each reference of this one names, with the base URI of its file. A reference the registry cannot
    resolve names nothing: validation meets the same one and refuses the document."""
    for key in _REFERENCES:
        reference = schema.get(key)
        if isinstance(reference, str):
            try:
                contents = registry.resolver(base_uri=base).lookup(reference).contents
            except Unresolvable:
                continue
            if isinstance(contents, dict):
                yield contents, urldefrag(urljoin(base, reference)).url


def _read_base(schema: dict[str, JsonValue], base: str) -> str:
    return urljoin(base, _resource(schema).id() or "") if isinstance(schema.get("$id", schema.get("id")), str) else base


def read_key_types(metaschema: dict[str, JsonValue]) -> dict[str, tuple[str, ...]]:
    """The JSON types the metaschema allows for each property name, over every schema that declares the property, in the
    metaschema and in every bundled schema its references reach: a type or a list of types, those of what a reference
    names, and those of any branch of an allOf, anyOf or oneOf. A name with no declared type is left out."""
    base = _read_base(metaschema, "")
    registry = bundled_registry().with_resource(base, _resource(metaschema))
    found: dict[str, dict[str, None]] = {}
    visited: set[int] = set()
    pending = [(metaschema, base)]

    def find_types(schema: dict[str, JsonValue], base: str, path: frozenset[int]) -> list[str]:
        if id(schema) in path:
            return []
        base = _read_base(schema, base)
        declared = schema.get("type")
        types = (
            [declared]
            if isinstance(declared, str)
            else [t for t in declared if isinstance(t, str)]
            if isinstance(declared, list)
            else []
        )
        along = path | {id(schema)}
        for target, target_base in _follow_references(registry, schema, base):
            types += find_types(target, target_base, along)
        for word in ("allOf", "anyOf", "oneOf"):
            branches = schema.get(word)
            for branch in branches if isinstance(branches, list) else ():
                types += find_types(branch, base, along) if isinstance(branch, dict) else []
        return types

    while pending:
        schema, base = pending.pop()
        if id(schema) in visited:
            continue
        visited.add(id(schema))
        base = _read_base(schema, base)
        properties = schema.get("properties")
        for name, declaration in (properties if isinstance(properties, dict) else {}).items():
            if isinstance(declaration, dict):
                found.setdefault(name, {}).update(dict.fromkeys(find_types(declaration, base, frozenset())))
        pending.extend((sub, base) for sub in _subschemas(schema))
        pending.extend(_follow_references(registry, schema, base))
    return {name: tuple(types) for name, types in found.items() if types}
