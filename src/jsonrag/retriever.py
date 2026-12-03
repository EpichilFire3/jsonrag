"""The base of every retriever class codegen writes."""

import logging
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from functools import cache, cached_property
from pathlib import Path
from typing import ClassVar, get_args

from pydantic import JsonValue

from jsonrag import pointers
from jsonrag.adapter import Adapter
from jsonrag.aggregate import Aggregation
from jsonrag.context import SMALL_MAX_UNITS, TOP, Context, assemble, find_minimum
from jsonrag.contracts import Diagnostic, UnitGraph
from jsonrag.document import parse
from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.failures import Fix
from jsonrag.leaf_table import LeafTable, ListedValues, SearchOptions, list_closest, read_declared
from jsonrag.local_embedder import default_embedder
from jsonrag.mapping import JSONPATH
from jsonrag.matching import Index, Ranking
from jsonrag.places import read_places
from jsonrag.protocols import Embedder
from jsonrag.render import Renderer, Result
from jsonrag.search import Searcher, SearchHit, Source, find_pointers, make_reach
from jsonrag.search_arguments import (
    SearchRefused,
    parse_aggregate_arguments,
    parse_arguments,
    read_aggregate_arguments,
    read_arguments,
)
from jsonrag.tokens import count_tokens
from jsonrag.tools import ToolAnswer, Toolbox, ToolSpecs
from jsonrag.validation import CoercionDiagnostic, DocumentRefused, check_version, validate
from jsonrag.views import write_views

logger = logging.getLogger(__name__)

DEFAULT_CACHE_DIRECTORY = Path("~/.cache/json-rag/embeddings").expanduser()


@cache
def load_default_embedder() -> Embedder:
    """bge-base at its pinned revision, loaded once per process: its ONNX session is hundreds of megabytes."""
    return default_embedder()


@contextmanager
def _log_duration(phase: str) -> Iterator[None]:
    """One DEBUG line, "<phase> in <seconds> s", when the block ends: the benchmark reads where a build's time goes."""
    started = time.perf_counter()
    yield
    logger.debug("%s in %.2f s", phase, time.perf_counter() - started)


@contextmanager
def _refuse_if_too_deep(refusal: type[ValueError], subject: str) -> Iterator[None]:
    """A RecursionError inside the block is a document whose nesting, or whose chain of references, the walks cannot
    follow: the stack is the limit, and the walks are recursive on purpose. Only the walks of a document go inside it:
    an error the caller's embedder raises is not one."""
    try:
        yield
    except RecursionError as error:
        raise refusal(f"{subject}: its nesting or a chain of its references is too deep to walk") from error


class Retriever:
    """Codegen binds each subclass to one metaschema and one adapter; nothing binds them at runtime."""

    metaschema: ClassVar[dict[str, JsonValue]]
    adapter: ClassVar[Adapter]

    def __init__(
        self,
        document: Path | str | bytes,
        *,
        strict: bool = False,
        fixes: Sequence[Fix | Mapping[str, JsonValue]] = (),
        embedder: Embedder | None = None,
        cache_directory: Path | None = None,
        budget: int | None = None,
        ranking: Ranking = "hybrid",
    ) -> None:
        """Build from a path, which names a JSON or YAML file, or from the document's own text.

        Raises LoadError or CapError for a document that cannot be parsed or is over a cap, and DocumentRefused for
        one of another version, one that is not an instance of the metaschema even after coercion, or one nested or
        chained by references too deep to walk; strict also refuses a document that needs coercion. Nothing is built
        then. A refusal for the metaschema holds every failure left, each with the fix it proposes or none. `fixes`
        are the proposed fixes, as the refusal gives them, that the caller approves: each is applied and recorded as a
        diagnostic, and FixRefused names one that matches nothing, is not of the product's list or comes with strict.

        The build forms the unit graph, writes the document card, embeds each primary unit's view texts through the
        vector cache and renders every primary unit by default. `embedder` is bge-base at its pinned revision by
        default; an error it raises reaches the caller. `cache_directory` defaults to the shared embedding cache, and
        an embedder that declares no model and revision is not cached. `budget` is the default of every retrieve and
        caps the whole prompt text; ValueError when it is below the card's tokens. `ranking` is "hybrid" or "dense".
        """
        if ranking not in get_args(Ranking):
            raise ValueError(f"ranking must be one of {', '.join(get_args(Ranking))}, not {ranking!r}")
        with _log_duration("parsed the document"):
            parsed = parse(document, self.adapter.mapping)
        check_version(parsed, self.adapter, type(self).__name__)
        with _refuse_if_too_deep(DocumentRefused, parsed.name):
            with _log_duration("validated the document"):
                coercions = validate(parsed, self.metaschema, self.adapter, strict, fixes)
            self.document: JsonValue = parsed.value
            with _log_duration("formed the unit graph"):
                self.graph: UnitGraph = self.adapter.build_graph(parsed)
            self.diagnostics: list[Diagnostic] = [*coercions, *self.graph.diagnostics]
            with _log_duration("wrote the document card"):
                self.card: str = self.adapter.write_card(self.graph, self.document)
            self._card_tokens = count_tokens(self.card)
            if budget is not None and budget < self._card_tokens:
                raise ValueError(f"budget {budget} is below the document card's {self._card_tokens} tokens")
            self._budget = budget
            self._ranking: Ranking = ranking
            self._renderer = Renderer(self.document, self.graph, self.adapter.mapping)
            self._primary = self._renderer.list_primary()
            self._types = [self._renderer.units[pointer].type for pointer in self._primary]
            with _log_duration("wrote the view texts"):
                views = [write_views(self._renderer, pointer) for pointer in self._primary]
            with _log_duration("rendered every primary unit"):
                self._renderer.render_primary()
            components = self.adapter.mapping.component_schemas
            self._declared = read_declared(self.document, self.adapter.mapping, self._renderer.units)
            schema_roots = frozenset(
                "".join(f"/{pointers.escape(str(part))}" for part in match.parts)
                for path in (components.paths if components else ())
                for match in JSONPATH.finditer(path, self.document)
            )
            with _log_duration("placed the values"):
                placed = read_places(self.metaschema, self.document, components, schema_roots)
            self._table = LeafTable(
                self.document,
                units=frozenset(self._renderer.units),
                name_maps=self._renderer.name_maps,
                placed=placed,
                schema_roots=schema_roots,
                declared=self._declared,
            )
        if embedder is None:
            with _log_duration("loaded the embedder"):
                embedder = load_default_embedder()
        is_cached = bool(embedder.model and embedder.revision)
        self._index = Index(
            views, embedder, FileEmbeddingCache(cache_directory or DEFAULT_CACHE_DIRECTORY) if is_cached else None
        )

    def retrieve(self, query: str, budget: int | None = None, *, types: Sequence[str] | None = None) -> Context:
        """The Context of the query: the card, a blank line and the top 10 primary units in unquoted notation, by the
        ranking the retriever was built with. With no budget here or at construction the list is 8,000 tokens and the
        card sits outside it; with one it caps the whole text, results that do not fit become stubs and the
        lowest-ranked are dropped when stubs for all of them do not fit. Units of every primary type are ranked
        together, or with `types` those of the types named only. Raises ValueError for a type that is not a primary
        unit type of the mapping, and for a budget below the card plus the separator and the stub of the first-ranked
        result. A type with no unit in the document ranks nothing."""
        budget = self._budget if budget is None else budget
        among = None
        if types is not None:
            wanted = self.adapter.mapping.require_primary(types)
            among = [position for position, unit_type in enumerate(self._types) if unit_type in wanted]
        ranked = [
            (self._primary[position], score) for position, score in self._index.rank(query, self._ranking, TOP, among)
        ]
        if budget is not None and budget < (minimum := find_minimum(self._renderer, self._card_tokens, ranked)):
            raise ValueError(f"budget {budget} is below {minimum}, the card, a separator and the first result's stub")
        size = len(self._primary) if among is None else len(among)
        return assemble(self._renderer, self.card, ranked, budget, is_large=size > SMALL_MAX_UNITS)

    def get(self, pointer: str) -> Result:
        """The node at the pointer: for a primary unit its default render, for any other node the same policy,
        rendered when first asked for. Raises ValueError for a pointer that names no node, or whose node is nested or
        chained by references too deep to walk."""
        located = self._locate(pointer)
        with _refuse_if_too_deep(ValueError, f"pointer {pointer!r}"):
            return self._renderer.get(located)

    def expand(self, pointer: str, depth: int | None = None) -> Result:
        """The deepest expansion of the node that fits 4,000 tokens, each reference beyond it an `$omitted` stub;
        expanding a stub's target continues. A depth bounds the hops followed. Raises ValueError for a pointer that
        names no node or one nested or chained by references too deep to walk, and for a negative depth."""
        if depth is not None and depth < 0:
            raise ValueError(f"depth must be at least 0, not {depth}")
        located = self._locate(pointer)
        with _refuse_if_too_deep(ValueError, f"pointer {pointer!r}"):
            return self._renderer.expand(located, depth)

    def _locate(self, pointer: str) -> str:
        """The RFC 6901 pointer, a `$ref`'s `#` fragment read as one, checked to name a node of the document."""
        located = pointers.read_pointer(pointer)
        try:
            pointers.resolve(self.document, located)
        except LookupError as error:
            omitted = next(
                (
                    entry
                    for entry in self.diagnostics
                    if isinstance(entry, CoercionDiagnostic)
                    and entry.coerced == "omitted"
                    and located.startswith(entry.pointer)
                    and located[len(entry.pointer) :][:1] in ("", "/")
                ),
                None,
            )
            reason = (
                f"{omitted.pointer} was omitted by {omitted.code.split('.')[0]}: {omitted.message}"
                if omitted
                else str(error)
            )
            raise ValueError(f"pointer {pointer!r} names no node of the document: {reason}") from error
        return located

    @cached_property
    def _searcher(self) -> Searcher:
        units = self._renderer.units
        return Searcher(
            Source(
                self.document,
                self._table,
                units,
                self._primary,
                self._renderer.name_maps,
                lambda unit: self._renderer.read(unit)[1],
                self._locate,
                make_reach(units, self._primary),
            )
        )

    def search(
        self,
        keyword: str | None = None,
        *,
        scope: str = "both",
        jsonpath: str | None = None,
        filters: Sequence[Mapping[str, JsonValue]] = (),
        links_to: str | None = None,
        linked_from: str | None = None,
        within: str | None = None,
        sort: str | None = None,
        limit: int = 10,
    ) -> list[SearchHit]:
        """Direct search over the keys and values of the document. Each hit is a unit with what matched in it, as a pruned
        tree of at most 4,000 tokens; a unit is a hit when every argument given has a match in it. `scope` is "keys",
        "values" or "both"; a filter is a dictionary with a key and one of equals, in, range (min and max), prefix or
        exists, or a datatype with or without a key; `links_to` and `linked_from` are pointers, each standing for the unit
        it is in, and keep the units that link to it and the units it links to, by the links the mapping declares;
        `sort` is "relevance" (the default with a keyword), "document"
        (the default otherwise) or "name". Raises SearchRefused, naming the argument, for input it cannot honour; a
        valid search that matches nothing gives an empty list."""
        return self._searcher.search(
            read_arguments(keyword, scope, jsonpath, filters, links_to, linked_from, within, sort, limit)
        )

    def search_arguments(self, arguments: Mapping[str, JsonValue]) -> list[SearchHit]:
        """The same search, its arguments as one dictionary checked against the JSON Schema of the search arguments."""
        return self._searcher.search(parse_arguments(arguments))

    def aggregate(
        self,
        keyword: str | None = None,
        *,
        scope: str = "both",
        jsonpath: str | None = None,
        filters: Sequence[Mapping[str, JsonValue]] = (),
        links_to: str | None = None,
        linked_from: str | None = None,
        within: str | None = None,
        value: str | None = None,
        group: str | None = None,
        percentiles: Sequence[int | float] = (),
    ) -> Aggregation:
        """Counts over the units `search` would return for the same keyword, JSONPath, filters, links and `within`
        with no limit; with none of the first four, every unit of the primary types, inside `within` when given. With a
        `value` (a key of search options, or a place of one) it also gives how many values the units hold, their sum and mean over the
        numbers, how many are no number, and each of the `percentiles` (0 to 100, nearest rank, over numbers or over
        strings, as a value of the document with its pointer). With a `group` (a key or a place too) it gives that for each of
        the 20 groups with the most units, and the number of groups and of units left out, those in no listed group; a
        unit with two group values is in both groups. A value belongs to the innermost unit around it. Raises SearchRefused, naming the argument, for an
        unknown key, a percentile outside 0 to 100 or without a value, and a percentile of a key that holds numbers
        and strings in the units; a selection of no unit gives 0 units and no statistics."""
        return self._searcher.aggregate(
            read_aggregate_arguments(
                keyword, scope, jsonpath, filters, links_to, linked_from, within, value, group, percentiles
            )
        )

    def aggregate_arguments(self, arguments: Mapping[str, JsonValue]) -> Aggregation:
        """The same aggregation, its arguments as one dictionary checked against their JSON Schema."""
        return self._searcher.aggregate(parse_aggregate_arguments(arguments))

    def find_pointers(self, jsonpath: str) -> list[str]:
        """The pointers into the document of what an RFC 9535 JSONPath selects in its reference-transparent view: a
        `$ref` navigates as its target, which gives the target's own pointer, and a target already followed in the
        unit ends the walk. A path of the form `$..name` has no such rule and no node limit, and answers in document
        order. Raises SearchRefused for a path that does not parse, one that passes 2,000,000 nodes and one whose descent
        is too deep for the path library to follow (never for that form)."""
        return find_pointers(
            self.document, jsonpath, name_maps=self._renderer.name_maps, units=frozenset(self._renderer.units)
        )

    def search_options(self) -> SearchOptions:
        """The filter keys the adapter declares with their values and counts, every other key with its number of
        distinct scalar values, the datatypes present in each vocabulary and the sorts."""
        return self._searcher.options

    def list_values(self, key: str, prefix: str | None = None) -> ListedValues:
        """The key's 20 most frequent values with their counts, how many distinct values it has and how many
        occurrences the rest account for. Raises SearchRefused for a key absent from search options."""
        if key not in self._searcher.keys:
            raise SearchRefused(
                f"key: {key!r} is not a key of search options; the closest are {list_closest(key, self._searcher.keys)}"
            )
        return self._table.list_values(key, prefix)

    @cached_property
    def _toolbox(self) -> Toolbox:
        return Toolbox(
            self.adapter.mapping, self.document, self._renderer, self._index, self._primary, self._declared, self
        )

    def tool_specs(self, *, measured: bool = True, schema: bool = True) -> ToolSpecs:
        """The tool specs a surface wraps: the default preset (hybrid), the reply reader it assumes (the repair
        parser, `jsonrag.repair.read_reply`) and the two sets, each left empty when its flag is False. The measured set
        is P3's four tools under the mapping's names; the schema set is search, aggregate, get, expand, list_values
        and search_options, whose JSON Schemas inline an enum only where the document holds at most 20 values."""
        return self._toolbox.specs(measured=measured, schema=schema)

    def call_tool(
        self, name: str, arguments: str | Mapping[str, JsonValue], *, measured: bool = True, schema: bool = True
    ) -> ToolAnswer:
        """The answer to one call of an enabled tool, its arguments as JSON text or a dictionary. An error is an answer
        with `is_error` set, never an exception: the measured tools' behind `Error: `, a schema tool's as the method it
        calls words it."""
        return self._toolbox.call(name, arguments, measured=measured, schema=schema)
