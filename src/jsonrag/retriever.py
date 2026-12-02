"""The base of every retriever class codegen writes."""

from typing import ClassVar

from pydantic import JsonValue

from jsonrag.adapter import Adapter


class Retriever:
    """Codegen binds each subclass to one metaschema and one adapter; nothing binds them at runtime."""

    metaschema: ClassVar[dict[str, JsonValue]]
    adapter: ClassVar[Adapter]
