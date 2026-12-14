"""The base of every retriever class codegen writes."""

import logging
import time
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from functools import cache, cached_property
from pathlib import Path
from typing import ClassVar, Self, get_args

from pydantic import JsonValue

from jsonrag import pointers
from jsonrag.adapter import Adapter
from jsonrag.aggregate import Aggregation
from jsonrag.card import write_set_card
from jsonrag.context import (
    CARD_SEPARATOR,
    ENTRY_SEPARATOR,
    LIST_BUDGET,
    Context,
    Division,
    Match,
    ResultCap,
    assemble,
    find_minimum,
)
from jsonrag.contracts import Diagnostic, UnitGraph
from jsonrag.document import ParsedDocument, parse
from jsonrag.document_set import DocumentSet, Part
from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag.failures import Fix
from jsonrag.leaf_table import TOP_VALUES, LeafTable, ListedValues, SearchOptions, read_declared
from jsonrag.loader import DEFAULT_CAPS, Caps
from jsonrag.local_embedder import default_embedder
from jsonrag.mapping import JSONPATH
from jsonrag.matching import DENSE_WEIGHT, FUSION_WEIGHTS, Index, Ranking
from jsonrag.places import read_places
from jsonrag.protocols import Embedder
from jsonrag.provisional import Ranked
from jsonrag.query_card import write_query_card
from jsonrag.render import REST, REST_NAME, Renderer, Result, name_references
from jsonrag.saved_build import (
    BuildArguments,
    SavedBuild,
    SavedBuildRefused,
    read_build,
    read_ranking,
    write_build,
)
from jsonrag.search import SearchHit
from jsonrag.search_arguments import (
    parse_aggregate_arguments,
    parse_arguments,
    read_aggregate_arguments,
    read_arguments,
)
from jsonrag.serialise import write
from jsonrag.tokens import count_tokens
from jsonrag.tools import ToolAnswer, Toolbox, ToolSpecs
from jsonrag.validation import (
    CoercionDiagnostic,
    DocumentRefused,
    SkippedDocument,
    check_version,
    find_skipped,
    read_fixes,
    validate,
)
from jsonrag.views import write_lexical, write_views

logger = logging.getLogger(__name__)

DEFAULT_CACHE_DIRECTORY = Path("~/.cache/jsonrag/embeddings").expanduser()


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


def _write_lexical_texts(parts: Sequence[Part]) -> list[str]:
    """The lexical text of each primary unit, in the order of the index's segments."""
    return [write_lexical(part.renderer, pointer) for part in parts for pointer in part.primary]


def _require_ranking(ranking: str, embedder: Embedder | None) -> None:
    if ranking not in get_args(Ranking):
        raise ValueError(f"ranking must be one of {', '.join(get_args(Ranking))}, not {ranking!r}")
    if ranking == "lexical" and embedder is not None:
        raise ValueError('embedder and ranking="lexical" cannot be given together: a lexical ranking embeds nothing')


def _require_fusion_weight(fusion_weight: float) -> None:
    if fusion_weight not in FUSION_WEIGHTS:
        raise ValueError(f"fusion_weight must be one of {', '.join(map(str, FUSION_WEIGHTS))}, not {fusion_weight}")


def _resolve_embedder(embedder: Embedder | None, ranking: Ranking) -> Embedder | None:
    """The embedder to use: None under `lexical`, which embeds nothing, so no model is loaded."""
    if ranking == "lexical":
        return None
    if embedder is not None:
        return embedder
    with _log_duration("loaded the embedder"):
        return load_default_embedder()


def _open_cache(embedder: Embedder | None, cache_directory: Path | None) -> FileEmbeddingCache | None:
    """The vector cache of an embedder that declares a model and revision, else None: its vectors are not cached."""
    return (
        FileEmbeddingCache(cache_directory or DEFAULT_CACHE_DIRECTORY)
        if embedder and embedder.model and embedder.revision
        else None
    )


class Retriever:
    """Codegen binds each subclass to one metaschema and one adapter; nothing binds them at runtime."""

    metaschema: ClassVar[dict[str, JsonValue]]
    adapter: ClassVar[Adapter]

    def __init__(
        self,
        document: Path | str | bytes | Sequence[Path | str | bytes],
        *,
        strict: bool = False,
        fixes: Sequence[Fix | Mapping[str, JsonValue]] = (),
        embedder: Embedder | None = None,
        cache_directory: Path | None = None,
        budget: int | None = None,
        ranking: Ranking = "hybrid",
        fusion_weight: float = DENSE_WEIGHT,
        result_cap: ResultCap = "until_full",
        division: Division | None = None,
        whole_document: bool = True,
        rest_unit: bool = True,
        query_card: bool = False,
        max_bytes: int = DEFAULT_CAPS.bytes,
        max_depth: int = DEFAULT_CAPS.depth,
        max_aliases: int = DEFAULT_CAPS.aliases,
        max_units: int = DEFAULT_CAPS.units,
    ) -> None:
        """Build from a path, which names a JSON or YAML file, from the document's own text, or from a set: a list
        whose items are each of those. A YAML stream of several documents is a set too, and so is a list of one.

        A document given alone behaves as it always did. In a set one index ranks every document's units, a document
        is named by its path as given (a document of a stream by its position too, `path[1]`; text by its position in
        the list), and an id, a result and a hit carry `<document>#<pointer>`. The mapping may say how a document is
        recognised: in a set the others are skipped, and listed on `skipped`. `max_bytes`, `max_depth`, `max_aliases`
        and `max_units` cap each document of a set; a YAML stream is capped at four times `max_bytes` in all.

        Raises LoadError or CapError for a document that cannot be parsed or is over a cap, ValueError for a `max_units`
        below 1, and DocumentRefused for
        one of another version, one that is not an instance of the metaschema even after coercion, one nested or
        chained by references too deep to walk, and a set of which no document is recognised; one refusal lists every
        refused document of a set. strict also refuses a document that needs coercion. ValueError for an empty list
        and for two documents of one name. Nothing is built then. A refusal for the metaschema holds every failure
        left, each with the fix it proposes or none. `fixes` are the proposed fixes, as the refusal gives them, that
        the caller approves: each is applied and recorded as a diagnostic, and FixRefused names one that matches
        nothing, is not of the product's list or comes with strict. In a set a fix names its document by the name the
        set gives it, applies to that document only, and FixRefused names one whose document the set did not build.

        The build forms the unit graph, writes the document card, embeds each primary unit's view texts through the
        vector cache and renders every primary unit by default; under `ranking="lexical"` it embeds nothing, loads no
        model; `embedder` is bge-base at its pinned revision by default; an error it raises
        reaches the caller. `cache_directory` defaults to the shared embedding cache, and
        an embedder that declares no model and revision is not cached. `budget` is the default of every retrieve and
        caps the whole prompt text; ValueError when it is below the card's tokens. `ranking` is "hybrid", "dense" or
        "lexical"; ValueError for `embedder` given with "lexical" and for a `fusion_weight` other than 0.5 or 0.75, before anything is built. Under "hybrid",
        `fusion_weight` (0.5 or 0.75) is the share of the fused score that the dense order takes, the bm25-ident order
        taking the rest: 0.5 fuses the two at equal weight. A unit that no view of the mapping writes in full is also
        indexed by its whole text under bm25-ident, which is never embedded.

        Five settings shape what a Context holds. `result_cap` is how many ranked results it takes at most, 10, 20 or 40,
        or "until_full". Under the rank-greedy division the results are added whole in rank order, a result that does
        not fit becomes its stub, and assembly goes on until the next stub does not fit or the cap is reached, with no
        stub held back for the later results. `division` is "rank-greedy" or "equal-split" for a numeric cap, and by
        default the size rule picks (equal-split above 100 primary units); equal-split divides the list budget among
        the cap's results; "until_full" is always rank-greedy. `whole_document` makes the Context the card and the whole
        document, when that fits the budget.
        `rest_unit` ranks everything outside every primary unit as one more unit. `query_card` writes, after the
        document card, the counts and value lists for the keys and closed-vocabulary values the query names, in at most
        300 tokens and inside the budget; it is an opt-in setting, off unless set.
        """
        _require_ranking(ranking, embedder)
        _require_fusion_weight(fusion_weight)
        if max_units < 1:
            raise ValueError(f"max_units must be at least 1, not {max_units}")
        caps = Caps(bytes=max_bytes, depth=max_depth, units=max_units, aliases=max_aliases)
        with _log_duration("parsed the document"):
            parsed, is_set = self._parse(document, caps)
        recognised, skipped = self._recognise(parsed)
        with _log_duration("validated the document"):
            validated = self._validate(recognised, strict, fixes, is_set=is_set)
        self._arguments = BuildArguments(
            strict=strict,
            fixes=tuple(fix if isinstance(fix, Fix) else Fix.model_validate(fix) for fix in fixes),
            max_bytes=max_bytes,
            max_depth=max_depth,
            max_aliases=max_aliases,
            max_units=max_units,
        )
        parts, views = self._build(validated, is_set=is_set)
        card = write_set_card([(part.name, part.card) for part in parts]) if is_set else parts[0].card
        self._assemble(parts, skipped, card, is_set=is_set, budget=budget, ranking=ranking, has_rest=rest_unit)
        self._set_context_settings(fusion_weight, result_cap, division, whole_document, query_card)
        if rest_unit:
            for part in parts:
                if (rest := part.renderer.find_rest()) is not None:
                    views.append((f"{REST_NAME}\n{write(rest.value, 'minified')}",))
        embedder = _resolve_embedder(embedder, ranking)
        self._index = Index(
            views, embedder, _open_cache(embedder, cache_directory), lexical_texts=_write_lexical_texts(parts)
        )

    def _assemble(
        self,
        parts: Sequence[Part],
        skipped: tuple[SkippedDocument, ...],
        card: str,
        *,
        is_set: bool,
        budget: int | None,
        ranking: Ranking,
        has_rest: bool,
    ) -> None:
        """What a retriever holds besides its index and its build arguments, from its built or loaded parts. The index
        ranks the primary units, then the rest-of-document unit of each document that has one when `has_rest`."""
        self.skipped = skipped
        self._set = DocumentSet(parts, skipped, is_set=is_set)
        self.diagnostics: list[Diagnostic] = [entry for part in parts for entry in part.diagnostics]
        self.document: JsonValue = {part.name: part.document for part in parts} if is_set else parts[0].document
        self.card: str = card
        self._card_tokens = count_tokens(card)
        if budget is not None and budget < self._card_tokens:
            raise ValueError(f"budget {budget} is below the document card's {self._card_tokens} tokens")
        self._budget = budget
        self._ranking: Ranking = ranking
        self._primary = self._set.primary
        self._rest_ids = self._set.rest_ids if has_rest else []
        self._ranked_ids = [*self._primary, *self._rest_ids]
        self._types = [self._set.units[pointer].type for pointer in self._primary]
        if not is_set:
            self._renderer = parts[0].renderer

    def _set_context_settings(
        self,
        fusion_weight: float,
        result_cap: ResultCap,
        division: Division | None,
        whole_document: bool,
        query_card: bool,
    ) -> None:
        self._fusion_weight = fusion_weight
        self._query_card = query_card
        self._result_cap = result_cap
        self._division = division
        self._whole_document = whole_document
        self._wholes: dict[int, tuple[Match, ...] | None] = {}

    def save(self, path: Path | str) -> None:
        """Writes the saved build: one zip, stored without compression, of plain parts (the layout is in
        `jsonrag.saved_build`), holding what the build filled (the documents, their unit graphs, default renders and leaf
        tables, the view texts and their vectors, the card, the skipped documents and the diagnostics) and the
        manifest that says what it was made from. What queries have filled since, shares, expansions and stubs, is not
        saved. Raises FileExistsError for a path that exists, leaving the file there as it is, and SavedBuildRefused,
        writing nothing, for an embedder that declares no model or no revision. The file is written beside `path` and
        renamed, so a save that stops leaves nothing at `path`."""
        saved = SavedBuild(
            self._set.parts,
            self._set.is_set,
            self.skipped,
            self.card,
            self._index.views,
            self._index.vectors,
            self._arguments,
        )
        write_build(Path(path), saved, self.adapter.mapping, self.metaschema, self._index.embedder, self._ranking)

    @classmethod
    def load(
        cls,
        path: Path | str,
        *,
        embedder: Embedder | None = None,
        cache_directory: Path | None = None,
        budget: int | None = None,
        ranking: Ranking | None = None,
        fusion_weight: float = DENSE_WEIGHT,
        result_cap: ResultCap = "until_full",
        division: Division | None = None,
        whole_document: bool = True,
        query_card: bool = False,
    ) -> Self:
        """The retriever a saved build holds, which answers every call as the saved one did, with its card, skipped
        list and diagnostics. Nothing is built: no document is parsed, validated or coerced, and no unit, render, leaf
        table or document text is derived or embedded (the lexical text of a unit that no view writes in full is read again from the saved document). The default embedder is loaded unless `embedder` is given or
        `ranking` is "lexical", which loads none and checks none, and leaves the vectors of a hybrid or dense build
        unused; `cache_directory`, `budget`, `ranking`, `fusion_weight`, `result_cap`, `division`, `whole_document` and `query_card` are the constructor's, and a
        `ranking` left out is the one the build was made with; the rest-of-document unit is in the saved build or it is not. Raises ValueError for `embedder` given
        with "lexical" and for a `fusion_weight` other than 0.5 or 0.75, and SavedBuildRefused, naming what differs or the part, for a file whose format version,
        `jsonrag` version, this class's mapping or metaschema hash, or embedder model or revision is not this side's,
        for a build made with `ranking="lexical"` (it holds no vectors) loaded with another ranking, before any
        embedder is loaded, and for a missing, unreadable or altered part."""
        _require_fusion_weight(fusion_weight)
        if ranking is not None:
            _require_ranking(ranking, embedder)
        if ranking != "lexical":
            saved_ranking = read_ranking(Path(path))
            if ranking is None:
                ranking = saved_ranking
                _require_ranking(ranking, embedder)
            elif saved_ranking == "lexical":
                raise SavedBuildRefused(
                    'the file was built with ranking="lexical" and holds no vectors: load it with ranking="lexical"'
                )
        embedder = _resolve_embedder(embedder, ranking)
        with _log_duration("read the saved build"):
            saved = read_build(Path(path), cls.adapter.mapping, cls.metaschema, embedder)
        retriever = cls.__new__(cls)
        retriever._arguments = saved.arguments
        has_rest = len(saved.views) > sum(len(part.primary) for part in saved.parts)
        retriever._assemble(
            saved.parts,
            saved.skipped,
            saved.card,
            is_set=saved.is_set,
            budget=budget,
            ranking=ranking,
            has_rest=has_rest,
        )
        retriever._set_context_settings(fusion_weight, result_cap, division, whole_document, query_card)
        retriever._index = Index(
            saved.views,
            embedder,
            _open_cache(embedder, cache_directory),
            saved.vectors,
            _write_lexical_texts(saved.parts),
        )
        return retriever

    @property
    def graph(self) -> UnitGraph:
        """The unit graph of a document given alone; a set has one for each document."""
        if self._set.is_set:
            raise AttributeError("a set has one unit graph for each document")
        return self._set.parts[0].graph

    def _parse(
        self, document: Path | str | bytes | Sequence[Path | str | bytes], caps: Caps
    ) -> tuple[list[ParsedDocument], bool]:
        """The documents given and whether they are a set. Two of one name are refused: a result could not say which."""
        is_single = not isinstance(document, Sequence) or isinstance(document, str | bytes)
        sources = [document] if is_single else list(document)
        if not sources:
            raise ValueError("a set needs at least one document, and the list is empty")
        parsed: list[ParsedDocument] = []
        for position, source in enumerate(sources):
            label = None if is_single else str(source) if isinstance(source, Path) else str(position)
            parsed += parse(source, self.adapter.mapping, caps, label=label)
        repeated = [name for name, count in Counter(item.name for item in parsed).items() if count > 1]
        if repeated:
            raise ValueError(
                f"two documents are named {', '.join(map(repr, repeated))}: a document's name must be its own"
            )
        return parsed, not is_single or len(parsed) > 1

    def _recognise(self, parsed: list[ParsedDocument]) -> tuple[list[ParsedDocument], tuple[SkippedDocument, ...]]:
        found = [(item, find_skipped(item, self.adapter)) for item in parsed]
        skipped = tuple(entry for _, entry in found if entry is not None)
        recognised = [item for item, entry in found if entry is None]
        if recognised:
            return recognised, skipped
        recognition = self.adapter.mapping.recognition
        assert recognition is not None, "a mapping without recognition recognises every document"
        listing = "; ".join(
            f"{entry.name} holds {entry.found!r}" if entry.found is not None else f"{entry.name} holds nothing"
            for entry in skipped
        )
        raise DocumentRefused(
            f"{type(self).__name__} recognises a document by {recognition.path} matching {recognition.pattern!r}, "
            f"and no document does: {listing}"
        )

    def _validate(
        self,
        recognised: list[ParsedDocument],
        strict: bool,
        fixes: Sequence[Fix | Mapping[str, JsonValue]],
        *,
        is_set: bool,
    ) -> list[tuple[ParsedDocument, list[CoercionDiagnostic]]]:
        """Each recognised document checked for its version, then validated and coerced, with the approved fixes that
        name it. One refusal holds every document that failed, with the failures of all of them, so a caller sees the
        set's defects at once. A document given alone gets every fix, as it always did."""
        approved = (
            read_fixes(fixes, [item.name for item in recognised], strict) if is_set else {recognised[0].name: fixes}
        )
        validated, refusals = [], []
        for item in recognised:
            try:
                check_version(item, self.adapter, type(self).__name__)
                with _refuse_if_too_deep(DocumentRefused, item.name):
                    validated.append((item, validate(item, self.metaschema, self.adapter, strict, approved[item.name])))
            except DocumentRefused as refused:
                refusals.append(refused)
        if len(refusals) == 1:
            raise refusals[0]
        if refusals:
            raise DocumentRefused(
                "\n".join(map(str, refusals)), [failure for refused in refusals for failure in refused.failures]
            )
        return validated

    def _build(
        self, validated: list[tuple[ParsedDocument, list[CoercionDiagnostic]]], *, is_set: bool
    ) -> tuple[list[Part], list[tuple[str, ...]]]:
        """The graph, card, renders, views and leaf table of each document, phase by phase over all of them."""
        mapping = self.adapter.mapping
        graphs: list[UnitGraph] = []
        with _log_duration("formed the unit graph"):
            for item, _ in validated:
                with _refuse_if_too_deep(DocumentRefused, item.name):
                    graphs.append(self.adapter.build_graph(item))
        with _log_duration("wrote the document card"):
            cards = [self.adapter.write_card(graph, item.value) for graph, (item, _) in zip(graphs, validated)]
        renderers = [
            Renderer(item.value, graph, mapping, item.name if is_set else "")
            for graph, (item, _) in zip(graphs, validated)
        ]
        views: list[tuple[str, ...]] = []
        with _log_duration("wrote the view texts"):
            for renderer, (item, _) in zip(renderers, validated):
                with _refuse_if_too_deep(DocumentRefused, item.name):
                    views += [write_views(renderer, pointer) for pointer in renderer.list_primary()]
        with _log_duration("rendered every primary unit"):
            for renderer, (item, _) in zip(renderers, validated):
                with _refuse_if_too_deep(DocumentRefused, item.name):
                    renderer.render_primary()
        parts = []
        components = mapping.component_schemas
        for graph, card, renderer, (item, coercions) in zip(graphs, cards, renderers, validated):
            with _refuse_if_too_deep(DocumentRefused, item.name):
                declared = read_declared(item.value, mapping, renderer.units)
                schema_roots = frozenset(
                    "".join(f"/{pointers.escape(str(part))}" for part in match.location)
                    for path in (components.paths if components else ())
                    for match in JSONPATH.finditer(path, item.value)
                )
                with _log_duration("placed the values"):
                    unit_types = {pointer: unit.type for pointer, unit in renderer.units.items()}
                    placed = read_places(self.metaschema, item.value, components, schema_roots, unit_types)
                table = LeafTable(
                    item.value,
                    units=frozenset(renderer.units),
                    name_maps=renderer.name_maps,
                    placed=placed,
                    schema_roots=schema_roots,
                    declared=declared,
                    datetime_places=frozenset(mapping.datetime_places),
                )
            unread = [
                Diagnostic(
                    code="datetime.not_a_date",
                    severity="warning",
                    document=graph.document,
                    pointer=pointer,
                    message=f"{text!r} is at a datetime place and is no ISO 8601 date or time: kept as text, in no range or group",
                )
                for pointer, text in table.unparsed
            ]
            parts.append(
                Part(
                    item.name,
                    item.value,
                    graph,
                    [*coercions, *graph.diagnostics, *unread],
                    renderer,
                    renderer.list_primary(),
                    declared,
                    table,
                    card,
                )
            )
        return parts, views

    def retrieve(self, query: str, budget: int | None = None, *, types: Sequence[str] | None = None) -> Context:
        """The Context of the query: the card, a blank line and the ranked units in unquoted notation, by the ranking the
        retriever was built with. A document whose whole text fits beside the card is the Context as it is (unless
        `types` is given). Otherwise results are added in rank order up to the result cap, the primary units and the
        rest-of-document unit ranked together. With no budget here or at construction the list is 8,000 tokens and the
        card sits outside it; with one it caps the whole text. Under the rank-greedy division a result that does not
        fit becomes its stub and the list ends at the first stub that does not fit; under equal-split the list budget
        is divided among the cap's results. Units of every primary type are ranked together, or with
        `types` those of the types named only. Raises ValueError for a type that is not a primary unit type of the
        mapping, and for a budget below the card plus the separator and the stub of the first-ranked result. A type with
        no unit in the document ranks nothing."""
        budget = self._budget if budget is None else budget
        if self._whole_document and types is None and (whole := self._read_whole(budget)) is not None:
            text = CARD_SEPARATOR.join((self.card, ENTRY_SEPARATOR.join(match.text for match in whole)))
            return Context(text, count_tokens(text), (), whole)
        among = None
        if types is not None:
            wanted = self.adapter.mapping.require_primary(types)
            among = [position for position, unit_type in enumerate(self._types) if unit_type in wanted]
        limit = len(self._ranked_ids) if self._result_cap == "until_full" else self._result_cap
        ranked = self._index.rank(query, self._ranking, limit, among, self._fusion_weight)
        if budget is not None and budget < (
            minimum := find_minimum(self._set, self._card_tokens, ranked, self._ranked_ids)
        ):
            raise ValueError(f"budget {budget} is below {minimum}, the card, a separator and the first result's stub")
        size = len(self._primary) if among is None else len(among)
        head = self._write_head(query, budget, ranked)
        return assemble(
            self._set,
            head,
            ranked,
            self._ranked_ids,
            budget,
            size=size,
            cap=self._result_cap,
            division=self._division,
        )

    def _write_head(self, query: str, budget: int | None, ranked: Sequence[Ranked]) -> str:
        """The document card, and after it the query-aware card when the setting is on, the query earns one and the budget
        still holds the first result's stub beside it."""
        block = self.write_query_card(query) if self._query_card else ""
        if not block:
            return self.card
        head = CARD_SEPARATOR.join((self.card, block))
        if budget is not None and budget < find_minimum(self._set, count_tokens(head), ranked, self._ranked_ids):
            return self.card
        return head

    @cached_property
    def _closed_vocabularies(self) -> dict[str, tuple[str, ...]]:
        """The values of each closed-vocabulary key (at most TOP_VALUES, what list_values lists), declared filter keys included."""
        options = self._set.options
        closed = {name: tuple(values) for name, values in options.declared.items() if 0 < len(values) <= TOP_VALUES}
        for key, distinct in options.keys.items():
            if 0 < distinct <= TOP_VALUES:
                closed[key] = tuple(value for value, _ in self._set.list_values(key).values)
        return closed

    def write_query_card(self, query: str) -> str:
        """The query-aware card's block for the query, whatever the `query_card` setting: empty when the query names no key
        and no closed-vocabulary value of the document."""
        types = self.adapter.mapping.primary_unit_types
        noun = types[0].replace("_", " ") if len(types) == 1 else "unit"
        return write_query_card(
            query,
            self._closed_vocabularies,
            lambda key, value: self.aggregate(filters=[{"key": key, "equals": value}]).units,
            noun,
        )

    def _read_whole(self, budget: int | None) -> tuple[Match, ...] | None:
        """One match for each document, its text in the product's serialisation (a set's under a `<document>#` line
        each), when all of them fit what the budget leaves after the card and its separator, else None."""
        room = LIST_BUDGET if budget is None else budget - self._card_tokens - count_tokens(CARD_SEPARATOR)
        if room not in self._wholes:
            parts = self._set.parts
            if any(part.renderer.is_over_cap("", part.document, room) for part in parts):
                self._wholes[room] = None
            else:
                texts = [write(name_references(part.renderer.name, part.document)) for part in parts]
                if self._set.is_set:
                    texts = [f"{part.name}#\n{text}" for part, text in zip(parts, texts, strict=True)]
                self._wholes[room] = (
                    tuple(
                        Match(
                            (self._set.compose(part, REST),),
                            part.name,
                            0.0,
                            text,
                            count_tokens(text),
                            part.document,
                            (),
                            is_pruned=False,
                            is_stub=False,
                        )
                        for part, text in zip(parts, texts, strict=True)
                    )
                    if count_tokens(ENTRY_SEPARATOR.join(texts)) <= room
                    else None
                )
        return self._wholes[room]

    def get(self, pointer: str) -> Result:
        """The node at the pointer: for a primary unit its default render, for any other node the same policy,
        rendered when first asked for. In a set the pointer is `<document>#<pointer>`. Raises ValueError for a pointer
        that names no node, or whose node is nested or chained by references too deep to walk, and in a set for a
        pointer with no document name or whose document the set does not hold."""
        part, located = self._set.locate(pointer)
        with _refuse_if_too_deep(ValueError, f"pointer {pointer!r}"):
            return self._set.wrap(part, part.renderer.get(located))

    def expand(self, pointer: str, depth: int | None = None) -> Result:
        """The deepest expansion of the node that fits 4,000 tokens, each reference beyond it an `$omitted` marker;
        expanding a marker's target continues. A depth bounds the hops followed. Raises ValueError for a pointer that
        names no node or one nested or chained by references too deep to walk, and for a negative depth."""
        if depth is not None and depth < 0:
            raise ValueError(f"depth must be at least 0, not {depth}")
        part, located = self._set.locate(pointer)
        with _refuse_if_too_deep(ValueError, f"pointer {pointer!r}"):
            return self._set.wrap(part, part.renderer.expand(located, depth))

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
        valid search that matches nothing gives an empty list. Over a set the hits of every document come in one list,
        and `within`, `links_to` and `linked_from` name a document too, as `<document>#<pointer>`."""
        return self._set.search(
            read_arguments(keyword, scope, jsonpath, filters, links_to, linked_from, within, sort, limit)
        )

    def search_arguments(self, arguments: Mapping[str, JsonValue]) -> list[SearchHit]:
        """The same search, its arguments as one dictionary checked against the JSON Schema of the search arguments."""
        return self._set.search(parse_arguments(arguments))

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
        group_by: str | None = None,
    ) -> Aggregation:
        """Counts over the units `search` would return for the same keyword, JSONPath, filters, links and `within`
        with no limit; with none of the first four, every unit of the primary types, inside `within` when given. With a
        `value` (a key of search options, or a place of one) it also gives how many values the units hold, their sum and mean over the
        numbers, how many are no number, and each of the `percentiles` (0 to 100, nearest rank, over numbers, over
        strings or over dates and times as instants, a period by its start, as a value of the document with its pointer). With a `group` (a key or a place too) it gives that for each of
        the 20 groups with the most units, and the number of groups and of units left out, those in no listed group; a
        unit with two group values is in both groups. A `group` that is a datetime place can be grouped `group_by` "day",
        "month" or "year", by the date as written in the value's own offset; a value coarser than the group is in no
        group. A value belongs to the innermost unit around it. Raises SearchRefused, naming the argument, for an
        unknown key, a percentile outside 0 to 100 or without a value, and a percentile of a key that holds numbers
        and strings in the units; a selection of no unit gives 0 units and no statistics. Over a set it counts the units of
        every document, and a percentile's pointer is `<document>#<pointer>`."""
        return self._set.aggregate(
            read_aggregate_arguments(
                keyword, scope, jsonpath, filters, links_to, linked_from, within, value, group, percentiles, group_by
            )
        )

    def aggregate_arguments(self, arguments: Mapping[str, JsonValue]) -> Aggregation:
        """The same aggregation, its arguments as one dictionary checked against their JSON Schema."""
        return self._set.aggregate(parse_aggregate_arguments(arguments))

    def find_pointers(self, jsonpath: str) -> list[str]:
        """The pointers into the document of what an RFC 9535 JSONPath selects in its reference-transparent view: a
        `$ref` navigates as its target, which gives the target's own pointer, and a target already followed in the
        unit ends the walk. A path of the form `$..name` has no such rule and no node limit, and answers in document
        order. Raises SearchRefused for a path that does not parse, one with more than about 100 filter conditions or with
        conditions nested too deeply, one that passes 2,000,000 nodes and one whose descent is too deep for the path
        library to follow (never for that form). Over a set, each document's answer in turn."""
        return self._set.find_pointers(jsonpath)

    def search_options(self) -> SearchOptions:
        """The filter keys the adapter declares with their values and counts, every other key with its number of
        distinct scalar values, the datatypes present in each vocabulary and the sorts."""
        return self._set.options

    def list_values(self, key: str, prefix: str | None = None) -> ListedValues:
        """The key's 20 most frequent values with their counts, how many distinct values it has and how many
        occurrences the rest account for. Raises SearchRefused for a key absent from search options."""
        return self._set.list_values(key, prefix)

    @cached_property
    def _toolbox(self) -> Toolbox:
        return Toolbox(self.adapter.mapping, self._set, self._index, self, self._rest_ids)

    def tool_specs(self, *, measured: bool = True, schema: bool = False) -> ToolSpecs:
        """The tool specs a surface wraps: the default preset (hybrid), the reply reader it assumes (the repair
        parser, `jsonrag.repair.read_reply`) and the tools offered. The measured set is P3's four tools under the mapping's names; the schema set is search,
        aggregate, get, expand, list_values and search_options, whose JSON Schemas inline an enum only where the
        document holds at most 20 values. The defaults, `measured=True, schema=False`, are the preset: its seven tools
        are the four, in `.measured`, and search, aggregate and list_values, in `.schema`. Only `schema=True` puts all
        six of the schema set in `.schema` (ten tools with the measured four), and `measured=False` leaves `.measured`
        empty (with both flags False, nothing is offered).
        Each description says when to use the tool."""
        return self._toolbox.specs(measured=measured, schema=schema)

    def call_tool(
        self, name: str, arguments: str | Mapping[str, JsonValue], *, measured: bool = True, schema: bool = False
    ) -> ToolAnswer:
        """The answer to one call of an enabled tool, its arguments as JSON text or a dictionary. An error is an answer
        with `is_error` set, never an exception: the measured tools' behind `Error: `, a schema tool's as the method it
        calls words it. `measured` and `schema` are as in `tool_specs`: the defaults enable the preset's seven tools, and a
        call of get, expand or search_options needs `schema=True`."""
        return self._toolbox.call(name, arguments, measured=measured, schema=schema)
