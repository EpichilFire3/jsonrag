"""Where the sweep's document texts are embedded, and the text-embedding-3-large check.

Open data is embedded on a Kaggle GPU (`GpuCacheFiller`, which fills the shared vector cache); restricted data, FHIR and
the restricted workloads, is embedded on this machine and never sent to Kaggle (spec Failure 39). The routing guard is the
filler's own: it refuses a restricted workload before anything is staged, so this module never builds a restricted fill.

The 3-large check embeds the open-data formats through OpenRouter for each format's chosen standard pipeline and the recipe
pipeline. The seam is the embedder the sweep is given: tests give it a stub, and `large_embedder` is reached only by the CLI
at the attended run.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from statistics import fmean
from typing import Literal

import tiktoken

from jsonrag.contracts import Frozen
from jsonrag.embedding_cache import FileEmbeddingCache, embed_cached, make_cache_key
from jsonrag.local_embedder import LocalEmbedder
from jsonrag.protocols import Embedder
from jsonrag.remote import HttpEmbedder, ProviderPreferences
from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.filler import KAGGLE_CLI, DatasetLicence, GpuCacheFiller
from jsonrag_eval.question_sets import RESTRICTED_SOURCES, Format, SplitQuestion
from jsonrag_eval.routing import DataClass
from jsonrag_eval.spend import CostLog
from jsonrag_eval.sweep import Row, Selection, Sweeper
from jsonrag_eval.sweep_choice import Choices

LARGE_MODEL = "openai/text-embedding-3-large"
LARGE_REVISION = "openrouter-api"
LARGE_INPUT_LIMIT = 8_191
# USD per token when a reply carries no cost: USD 0.13 per million, as docs/research/jsonrag/experiments.md lists it
# (P1-embed-followup's 1.3e-7, and #52's USD 0.1634 for 1,257,055 tokens).
LARGE_PRICE_PER_TOKEN = 1.3e-7
SPEND_CAP_USD = 8.00  # the whole experiment's, which the answering runs share
# Run 1 embeds FHIR's MIMIC-IV-on-FHIR demo data on Kaggle as the open data it is; every uploaded copy keeps this notice.
ODBL = DatasetLicence(
    "ODbL-1.0",
    "The MIMIC-IV on FHIR demo data in this dataset is made available under the Open Data Commons Open Database License "
    "(ODbL) v1.0, https://opendatacommons.org/licenses/odbl/1-0/. Source: MIMIC-IV Clinical Database Demo on FHIR "
    "version 2.1.0, PhysioNet, https://physionet.org/content/mimic-iv-fhir-demo/.",
)
OPEN_WORKLOAD = "w-guru"  # a workload the routing guard classes open: the filler wants one to decide what it may send
RESTRICTED_WORKLOAD = "w-rest"


def data_class_of(document: str) -> DataClass:
    """A document is named from its source: `fhir/...` or a restricted workload's directory is restricted."""
    return "restricted" if document.partition("/")[0] in RESTRICTED_SOURCES else "open"


def texts_by_class(
    sweeper: Sweeper, questions: Iterable[SplitQuestion], selection: Selection | Mapping[Format, Selection]
) -> dict[DataClass, list[str]]:
    """The distinct document texts each data class needs embedded, in first-seen order. A selection given by format is
    each format's own: its questions need the texts of its selection only."""
    found: dict[DataClass, dict[str, None]] = {"open": {}, "restricted": {}}
    for question in questions:
        own = selection if isinstance(selection, Selection) else selection[question.format]
        found[data_class_of(question.document)].update(dict.fromkeys(sweeper.view_texts(question, own)))
    return {data_class: list(texts) for data_class, texts in found.items()}


def kaggle_route(document: str) -> Literal["open", "odbl", "restricted"]:
    """Where run 1 embeds a document's texts: FHIR goes to Kaggle under the ODbL notice, every other restricted workload
    stays on this machine (spec Technical constraints)."""
    if document.partition("/")[0] == "fhir":
        return "odbl"
    return data_class_of(document)


def odbl_filler(embedder: LocalEmbedder, name: str, workdir: Path, cli: Sequence[str] = KAGGLE_CLI) -> GpuCacheFiller:
    """The Kaggle fill of FHIR's texts, its uploaded copy carrying the ODbL notice."""
    return GpuCacheFiller(embedder, OPEN_WORKLOAD, name, workdir, cli, ODBL)


def embed_restricted(embedder: Embedder, cache: FileEmbeddingCache, texts: Sequence[str]) -> int:
    """Restricted texts embedded here, by the embedder given (the local one), into the cache; how many were given."""
    embed_cached(embedder, cache, texts, "document")
    return len(texts)


def kaggle_filler(
    embedder: LocalEmbedder, data_class: DataClass, name: str, workdir: Path, cli: Sequence[str] = KAGGLE_CLI
) -> GpuCacheFiller:
    """The Kaggle fill of one data class. A restricted class is built on a restricted workload, whose `upload` raises
    RoutingError before anything is staged or sent."""
    workload = RESTRICTED_WORKLOAD if data_class == "restricted" else OPEN_WORKLOAD
    return GpuCacheFiller(embedder, workload, name, workdir, cli)


def large_embedder(api_key: str, cost_log: CostLog) -> HttpEmbedder:
    """text-embedding-3-large through OpenRouter with data collection denied, its cost logged against the cap. Built only
    at the attended run, from a key the CLI reads then."""
    encoding = tiktoken.get_encoding("cl100k_base")
    return ClientFactory("w-big", cost_log).embedder(
        provider="openrouter",
        api_key=api_key,
        model=LARGE_MODEL,
        revision=LARGE_REVISION,
        input_limit=LARGE_INPUT_LIMIT,
        prefixes={"document": "", "query": ""},
        token_counter=lambda text: len(encoding.encode(text, disallowed_special=())),
        routing=ProviderPreferences.model_validate({"data_collection": "deny"}),
        price_per_token=LARGE_PRICE_PER_TOKEN,
        backoff=15.0,
    )


class SpendProjection(Frozen):
    tokens: int
    cost_usd: float
    is_within_cap: bool


def project_spend(
    embedder: Embedder,
    cache: FileEmbeddingCache,
    texts: Sequence[str],
    logged_usd: float,
    cap_usd: float = SPEND_CAP_USD,
) -> SpendProjection:
    """What embedding the texts the cache lacks would cost at the listed price, against what is left of the cap; no request
    is made. The check pauses before its first call when it is not within the cap (spec Failure 35)."""
    distinct = list(dict.fromkeys(texts))
    found = cache.get([make_cache_key(embedder, "document", text) for text in distinct])
    missing = [text for text, vector in zip(distinct, found, strict=True) if vector is None]
    tokens = sum(embedder.count_tokens(missing, "document"))
    cost = tokens * LARGE_PRICE_PER_TOKEN
    return SpendProjection(tokens=tokens, cost_usd=cost, is_within_cap=logged_usd + cost <= cap_usd)


def check_selection(choices: Choices, formats: Iterable[Format]) -> Selection:
    """The embedder check's pipelines: each chosen standard pipeline of an open-data format, and the recipe pipeline. Full
    jsonrag is not part of it (spec Behaviour 23)."""
    wanted = set(formats)
    pipelines = dict.fromkeys(c.setting.pipeline for c in choices.choices if c.format in wanted)
    return Selection(standard=tuple(pipelines), has_recipe=True, has_jsonrag=False)


def check_selections(choices: Choices, formats: Iterable[Format]) -> dict[Format, Selection]:
    """Each format's own embedder-check selection: its chosen standard pipeline and the recipe pipeline, so a format's
    questions never run under another format's choice (spec Behaviour 23)."""
    return {each: check_selection(choices, [each]) for each in dict.fromkeys(formats)}


class Beside(Frozen):
    """One setting's figures under both embedders. `is_chosen` marks the format's own chosen setting (its standard
    pipeline at its top-k), which is the one the check is about."""

    format: Format
    rung: str
    chunker: str | None
    size: int | None
    ranking: str
    budget: int
    k: int | None
    every_field_bge: float
    every_field_large: float
    fraction_bge: float
    fraction_large: float
    is_chosen: bool = False


def compare(bge: Iterable[Row], large: Iterable[Row], choices: Choices | None = None) -> list[Beside]:
    """The figures of the rows both embedders scored, per format and setting, bge-base beside text-embedding-3-large; with
    the choices, the rows of each format's chosen setting are marked."""
    chosen = {
        (
            c.format,
            "standard",
            c.setting.pipeline.chunker,
            c.setting.pipeline.size,
            c.setting.pipeline.ranking,
            c.setting.k,
        )
        for c in (choices.choices if choices else ())
    }

    def means(rows: Iterable[Row]) -> dict[tuple, tuple[float, float]]:
        grouped: dict[tuple, list[Row]] = defaultdict(list)
        for row in rows:
            if row.every_field is not None and row.rung != "jsonrag":
                grouped[row.format, row.rung, row.chunker, row.size, row.ranking, row.budget, row.k].append(row)
        return {
            key: (fmean(r.every_field is True for r in found), fmean(r.fraction or 0.0 for r in found))
            for key, found in grouped.items()
        }

    small, big = means(bge), means(large)
    return [
        Beside(
            format=key[0],
            rung=key[1],
            chunker=key[2],
            size=key[3],
            ranking=key[4],
            budget=key[5],
            k=key[6],
            every_field_bge=small[key][0],
            every_field_large=big[key][0],
            fraction_bge=small[key][1],
            fraction_large=big[key][1],
            is_chosen=(key[0], key[1], key[2], key[3], key[4], key[6]) in chosen,
        )
        for key in sorted(big, key=str)
        if key in small
    ]
