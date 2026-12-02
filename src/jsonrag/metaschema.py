"""Metaschemas, read from the product's bundled copies or a local file and never from the network."""

import json
from functools import cache
from pathlib import Path

from pydantic import JsonValue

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
    if not isinstance(schema, dict):
        raise MetaschemaError(f"{name!r} does not hold a JSON object")
    return schema
