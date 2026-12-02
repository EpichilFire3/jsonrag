"""The base of every retriever class codegen writes."""

from functools import cache
from pathlib import Path
from typing import ClassVar, get_args
from urllib.parse import unquote

from pydantic import JsonValue

from jsonrag import pointers
from jsonrag.adapter import Adapter
from jsonrag.context import SMALL_MAX_UNITS, TOP, Context, assemble, find_minimum
from jsonrag.contracts import Diagnostic, UnitGraph
from jsonrag.document import parse
from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.local_embedder import default_embedder
from jsonrag.matching import Index, Ranking
from jsonrag.protocols import Embedder
from jsonrag.render import Renderer, Result
from jsonrag.tokens import count_tokens
from jsonrag.validation import CoercionDiagnostic, check_version, validate
from jsonrag.views import write_views

DEFAULT_CACHE_DIRECTORY = Path("~/.cache/json-rag/embeddings").expanduser()


@cache
def load_default_embedder() -> Embedder:
    """bge-base at its pinned revision, loaded once per process: its ONNX session is hundreds of megabytes."""
    return default_embedder()


class Retriever:
    """Codegen binds each subclass to one metaschema and one adapter; nothing binds them at runtime."""

    metaschema: ClassVar[dict[str, JsonValue]]
    adapter: ClassVar[Adapter]

    def __init__(
        self,
        document: Path | str | bytes,
        *,
        strict: bool = False,
        embedder: Embedder | None = None,
        cache_directory: Path | None = None,
        budget: int | None = None,
        ranking: Ranking = "hybrid",
    ) -> None:
        """Build from a path, which names a JSON or YAML file, or from the document's own text.

        Raises LoadError or CapError for a document that cannot be parsed or is over a cap, and DocumentRefused for
        one of another version or one that is not an instance of the metaschema, even after coercion; strict also
        refuses a document that needs coercion. Nothing is built then.

        The build forms the unit graph, writes the document card, embeds each primary unit's view texts through the
        vector cache and renders every primary unit by default. `embedder` is bge-base at its pinned revision by
        default; an error it raises reaches the caller. `cache_directory` defaults to the shared embedding cache, and
        an embedder that declares no model and revision is not cached. `budget` is the default of every retrieve and
        caps the whole prompt text; ValueError when it is below the card's tokens. `ranking` is "hybrid" or "dense".
        """
        if ranking not in get_args(Ranking):
            raise ValueError(f"ranking must be one of {', '.join(get_args(Ranking))}, not {ranking!r}")
        parsed = parse(document, self.adapter.mapping)
        check_version(parsed, self.adapter, type(self).__name__)
        coercions = validate(parsed, self.metaschema, self.adapter, strict)
        self.document: JsonValue = parsed.value
        self.graph: UnitGraph = self.adapter.build_graph(parsed)
        self.diagnostics: list[Diagnostic] = [*coercions, *self.graph.diagnostics]
        self.card: str = self.adapter.write_card(self.graph, self.document)
        self._card_tokens = count_tokens(self.card)
        if budget is not None and budget < self._card_tokens:
            raise ValueError(f"budget {budget} is below the document card's {self._card_tokens} tokens")
        self._budget = budget
        self._ranking: Ranking = ranking
        self._renderer = Renderer(self.document, self.graph, self.adapter.mapping)
        self._primary = self._renderer.list_primary()
        embedder = load_default_embedder() if embedder is None else embedder
        is_cached = bool(embedder.model and embedder.revision)
        views = [write_views(self._renderer, pointer) for pointer in self._primary]
        self._index = Index(
            views, embedder, FileEmbeddingCache(cache_directory or DEFAULT_CACHE_DIRECTORY) if is_cached else None
        )
        self._renderer.render_primary()

    def retrieve(self, query: str, budget: int | None = None) -> Context:
        """The Context of the query: the card, a blank line and the top 10 primary units in unquoted notation, by the
        ranking the retriever was built with. With no budget here or at construction the list is 8,000 tokens and the
        card sits outside it; with one it caps the whole text, results that do not fit become stubs and the
        lowest-ranked are dropped when stubs for all of them do not fit. Raises ValueError for a budget below the card
        plus the separator and the stub of the first-ranked result."""
        budget = self._budget if budget is None else budget
        ranked = [(self._primary[position], score) for position, score in self._index.rank(query, self._ranking, TOP)]
        if budget is not None and budget < (minimum := find_minimum(self._renderer, self._card_tokens, ranked)):
            raise ValueError(f"budget {budget} is below {minimum}, the card, a separator and the first result's stub")
        return assemble(self._renderer, self.card, ranked, budget, is_large=len(self._primary) > SMALL_MAX_UNITS)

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
