"""The base of every retriever class codegen writes."""

from pathlib import Path
from typing import ClassVar

from pydantic import JsonValue

from jsonrag.adapter import Adapter
from jsonrag.contracts import Diagnostic
from jsonrag.document import parse
from jsonrag.validation import check_version, validate


class Retriever:
    """Codegen binds each subclass to one metaschema and one adapter; nothing binds them at runtime."""

    metaschema: ClassVar[dict[str, JsonValue]]
    adapter: ClassVar[Adapter]

    def __init__(self, document: Path | str | bytes, *, strict: bool = False) -> None:
        """Build from a path, which names a JSON or YAML file, or from the document's own text.

        Raises LoadError or CapError for a document that cannot be parsed or is over a cap, and DocumentRefused for
        one of another version or one that is not an instance of the metaschema, even after coercion; strict also
        refuses a document that needs coercion. Nothing is built then.
        """
        parsed = parse(document, self.adapter.mapping)
        check_version(parsed, self.adapter, type(self).__name__)
        coercions = validate(parsed, self.metaschema, self.adapter, strict)
        self.document: JsonValue = parsed.value
        self.diagnostics: list[Diagnostic] = [*coercions]
