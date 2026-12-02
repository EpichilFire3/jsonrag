"""Metaschemas, read from the product's bundled copies or a local file and never from the network."""

import json
from functools import cache
from pathlib import Path
from urllib.parse import urlsplit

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
    return Resource.from_contents(schema, default_specification=DRAFT202012)


def _registry(directory: Path) -> Registry[Schema]:
    """The drafts and the bundled metaschemas by $id; a reference with no scheme is a file beside the manifest."""

    def retrieve(uri: str) -> Resource[Schema]:
        if urlsplit(uri).scheme:
            raise Unresolvable(uri)  # neither bundled nor local: never fetched
        try:
            schema = json.loads((directory / uri).read_bytes())
        except (OSError, ValueError, RecursionError) as error:
            raise Unresolvable(uri) from error
        if not isinstance(schema, dict):
            raise Unresolvable(uri)
        return _resource(schema)

    registry = REGISTRY.combine(Registry(retrieve=retrieve))
    return registry.with_resources((uri, _resource(schema)) for uri, schema in load_bundled().items())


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


def _check_references(schema: dict[str, JsonValue], registry: Registry[Schema]) -> None:
    """Raise MetaschemaError for the first $ref that is neither bundled nor a readable local file."""
    resource = _resource(schema)
    resolver = registry.with_resource(resource.id() or "", resource).resolver(base_uri=resource.id() or "")
    pending = [(resource, resolver)]
    while pending:
        current, scope = pending.pop()
        reference = current.contents.get("$ref") if isinstance(current.contents, dict) else None
        if isinstance(reference, str):
            try:
                scope.lookup(reference)
            except Unresolvable as error:
                where = "inside the file" if reference.startswith("#") else "neither bundled nor a readable local file"
                raise MetaschemaError(f"references {reference!r}, which does not resolve: {where}") from error
        pending.extend((sub, scope.in_subresource(sub)) for sub in current.subresources())


def check_local_metaschema(name: str, schema: dict[str, JsonValue], directory: Path) -> None:
    """Raise MetaschemaError unless a local metaschema is a valid JSON Schema, and every $ref in it resolves.

    A bundled metaschema is ours, so it is not checked. Nothing is fetched: only a bundled $id or a file under
    directory resolves. A reference to another local file reads it, so one that does not parse fails here too.
    """
    if name.removesuffix("#") in load_bundled():
        return
    registry = _registry(directory)
    try:
        _check_dialect(schema, registry)
        _check_references(schema, registry)
    except (SchemaError, ValidationError) as error:
        raise MetaschemaError(f"{name!r} is not a valid JSON Schema at {error.json_path}: {error.message}") from error
    except MetaschemaError as error:  # before ValueError, which it is
        raise MetaschemaError(f"{name!r} {error}") from error
    except ValueError as error:
        raise MetaschemaError(f"{name!r} is not a valid JSON Schema: {error}") from error
    except RecursionError as error:
        raise MetaschemaError(f"{name!r} is nested deeper than the recursion limit") from error
