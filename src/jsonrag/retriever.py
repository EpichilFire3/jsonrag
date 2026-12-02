"""The base of every retriever class codegen writes."""

from pathlib import Path
from typing import ClassVar
from urllib.parse import unquote

from pydantic import JsonValue

from jsonrag import pointers
from jsonrag.adapter import Adapter
from jsonrag.contracts import Diagnostic, UnitGraph
from jsonrag.document import parse
from jsonrag.render import Renderer, Result
from jsonrag.validation import CoercionDiagnostic, check_version, validate


class Retriever:
    """Codegen binds each subclass to one metaschema and one adapter; nothing binds them at runtime."""

    metaschema: ClassVar[dict[str, JsonValue]]
    adapter: ClassVar[Adapter]

    def __init__(self, document: Path | str | bytes, *, strict: bool = False) -> None:
        """Build from a path, which names a JSON or YAML file, or from the document's own text.

        Raises LoadError or CapError for a document that cannot be parsed or is over a cap, and DocumentRefused for
        one of another version or one that is not an instance of the metaschema, even after coercion; strict also
        refuses a document that needs coercion. Nothing is built then.

        The build forms the unit graph, renders every primary unit by default and writes the document card.
        """
        parsed = parse(document, self.adapter.mapping)
        check_version(parsed, self.adapter, type(self).__name__)
        coercions = validate(parsed, self.metaschema, self.adapter, strict)
        self.document: JsonValue = parsed.value
        self.graph: UnitGraph = self.adapter.build_graph(parsed)
        self.diagnostics: list[Diagnostic] = [*coercions, *self.graph.diagnostics]
        self.card: str = self.adapter.write_card(self.graph, self.document)
        self._renderer = Renderer(self.document, self.graph, self.adapter.mapping)
        self._renderer.render_primary()

    def get(self, pointer: str) -> Result:
        """The node at the pointer: for a primary unit its default render, for any other node the same policy,
        rendered when first asked for. Raises ValueError for a pointer that names no node."""
        return self._renderer.get(self._locate(pointer))

    def expand(self, pointer: str, depth: int | None = None) -> Result:
        """The deepest expansion of the node that fits 4,000 tokens, each reference beyond it an `$omitted` stub;
        expanding a stub's target continues. A depth bounds the hops followed. Raises ValueError for a pointer that
        names no node or a negative depth."""
        if depth is not None and depth < 0:
            raise ValueError(f"depth must be at least 0, not {depth}")
        return self._renderer.expand(self._locate(pointer), depth)

    def _locate(self, pointer: str) -> str:
        """The RFC 6901 pointer, a `$ref`'s `#` fragment read as one, checked to name a node of the document."""
        located = unquote(pointer[1:]) if pointer.startswith("#") else pointer
        try:
            pointers.resolve(self.document, located)
        except LookupError as error:
            omitted = next(
                (
                    entry
                    for entry in self.diagnostics
                    if isinstance(entry, CoercionDiagnostic)
                    and entry.code == "coercion.omitted"
                    and located.startswith(entry.pointer)
                    and located[len(entry.pointer) :][:1] in ("", "/")
                ),
                None,
            )
            reason = f"{omitted.pointer} was omitted by coercion: {omitted.message}" if omitted else str(error)
            raise ValueError(f"pointer {pointer!r} names no node of the document: {reason}") from error
        return located
