"""The operation scorer: the operations a hit counts for, each query's measures over its ranked hits, and the
breakdowns the measures are reported in."""

import re
from collections.abc import Mapping, Sequence
from math import inf
from statistics import fmean
from typing import Literal

from pydantic import Field, JsonValue

from jsonrag.contracts import Frozen, Hit
from jsonrag.pointers import escape
from jsonrag_eval.queries import Operation, Query, Style, Workload

# bm25s 0.3.16's English stopwords (bm25s.stopwords.STOPWORDS_EN), which both BM25 tokenizers drop; copied
# because the evaluation package does not depend on bm25s.
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "but",
        "by",
        "for",
        "if",
        "in",
        "into",
        "is",
        "it",
        "no",
        "not",
        "of",
        "on",
        "or",
        "such",
        "that",
        "the",
        "their",
        "then",
        "there",
        "these",
        "they",
        "this",
        "to",
        "was",
        "will",
        "with",
    }
)
OverlapBin = Literal["0 to 0.2", "0.2 to 0.5", "above 0.5"]
_BINS: tuple[tuple[float, OverlapBin], ...] = ((0.2, "0 to 0.2"), (0.5, "0.2 to 0.5"), (1.0, "above 0.5"))


def overlaps(pointer: str, other: str) -> bool:
    """Whether the pointers are equal or one lies inside the other."""
    return pointer == other or pointer.startswith(other + "/") or other.startswith(pointer + "/")


def operation_root(operation: Operation) -> str:
    """The pointer of the operation's own subtree, /paths/<path>/<method>."""
    return f"/paths/{escape(operation.path)}/{operation.method.lower()}"


def counts_for(hit: Hit, operation: Operation) -> bool:
    """Whether the hit's covered pointers overlap the operation's own subtree, /paths/<path>/<method>. Content
    under components (2.0: definitions, parameters, responses) or under a path item's parameters lies outside
    every such subtree and credits no operation, however many reference it: transitive credit let a query-blind
    list of the most-referenced components score recall@10 0.985 (P1 card, Addendum 1)."""
    root = operation_root(operation)
    return hit.document == operation.file and any(overlaps(pointer, root) for pointer in hit.pointers)


class Score(Frozen):
    """One query's measures over one ranked list of hits."""

    query: str
    recall: dict[int, float] = Field(description="By k: the share of gold operations retrieved in the top k.")
    full_set: dict[int, bool] | None = Field(
        description="By k: every gold operation retrieved in the top k; null for a single-operation query."
    )
    reciprocal_rank: float = Field(description="Of the first hit retrieving a gold operation; 0 when none does.")
    pointer: dict[int, bool] | None = Field(
        description="By k: a hit from doc in the top k has a covered pointer equal to the gold pointer, an ancestor "
        "of it (the hit contains the field) or a descendant of it (the hit lies inside the field); null without a "
        "gold pointer."
    )


def score(query: Query, hits: Sequence[Hit], ks: Sequence[int]) -> Score:
    """A gold operation is retrieved at the first rank whose hit counts for it, or for an equivalent, in one of its
    files; one hit may retrieve several gold operations."""
    ranks = [
        next((rank for rank, hit in enumerate(hits, 1) if any(counts_for(hit, op) for op in gold.operations)), inf)
        for gold in query.gold
    ]
    target = query.gold_pointer
    covering = (
        rank
        for rank, hit in enumerate(hits, 1)
        if target is not None and hit.document == query.doc and any(overlaps(p, target) for p in hit.pointers)
    )
    pointer_rank = min(covering, default=inf)
    return Score(
        query=query.id,
        recall={k: sum(rank <= k for rank in ranks) / len(ranks) for k in ks},
        full_set={k: max(ranks) <= k for k in ks} if len(ranks) > 1 else None,
        reciprocal_rank=1 / min(ranks),
        pointer={k: pointer_rank <= k for k in ks} if target is not None else None,
    )


class Strata(Frozen):
    """The group a query falls in for each breakdown; a null field leaves it out of that breakdown."""

    workload: Workload
    style: Style
    quartile: int | None
    overlap: OverlapBin = Field(
        description="The share of the query's content words found in its gold operations' path, operationId or summary."
    )
    has_identifier: bool = Field(
        serialization_alias="identifier", description="The query contains a gold operationId or path template."
    )
    author: str
    specification: str | None = Field(description="The W-BIG document; null elsewhere.")


def _extract_words(text: str) -> set[str]:
    """Distinct lower-case runs of two or more letters, split at case changes too, so listPets gives list and pets,
    stopwords dropped. An acronym keeps its plural s, IDs giving ids, as bm25-ident reads it."""
    words = (word.lower() for word in re.findall(r"[A-Z]{2,}s(?![a-z])|[A-Z]+(?![a-z])|[A-Z]?[a-z]+", text))
    return {word for word in words if len(word) > 1 and word not in _STOPWORDS}


def _lookup(node: JsonValue, *keys: str) -> JsonValue:
    for key in keys:
        node = node.get(key) if isinstance(node, dict) else None
    return node


def stratify(query: Query, documents: Mapping[str, JsonValue]) -> Strata:
    """documents holds the parsed files of the query's gold operations, by file: overlap and the identifier flag
    are computed from the query and the document, not annotated."""
    vocabulary: set[str] = set()
    named = False
    for gold in query.gold:
        for file in gold.files:
            operation = _lookup(documents[file], "paths", gold.path, gold.method.lower())
            fields = [_lookup(operation, key) for key in ("operationId", "summary")]
            operation_id, summary = (field if isinstance(field, str) else "" for field in fields)
            vocabulary |= _extract_words(f"{gold.path} {operation_id} {summary}")
            # A template parameter stands for any one concrete segment, so /pets/42 names /pets/{petId}.
            parts = re.split(r"(\{[^/}]*\})", gold.path)
            path = "".join(r"[^/\s]+" if part.startswith("{") else re.escape(part) for part in parts)
            patterns = [path, re.escape(operation_id)] if operation_id else [path]
            # Whole tokens only: W-GURU has the gold path "/", which a substring test finds in "and/or".
            named = named or any(re.search(rf"(?<![\w/-]){p}(?![\w/-])", query.text, re.IGNORECASE) for p in patterns)
    words = _extract_words(query.text)
    overlap = len(words & vocabulary) / len(words) if words else 0.0
    return Strata(
        workload=query.workload,
        style=query.style,
        quartile=query.quartile,
        overlap=next(label for bound, label in _BINS if overlap <= bound),
        has_identifier=named,
        author=query.author,
        specification=query.doc if query.workload == "w-big" else None,
    )


class Row(Frozen):
    """The mean measures of one group in one breakdown."""

    by: str
    group: str
    queries: int
    recall: dict[int, float]
    mrr: float
    full_set: dict[int, float] | None = Field(
        description="Over the group's multi-operation queries; null when it has none."
    )
    pointer_recall: dict[int, float] | None = Field(
        description="Over the group's queries with a gold pointer; null when it has none."
    )


def report(results: Sequence[tuple[Strata, Score]]) -> list[Row]:
    """One row per group of every breakdown, the breakdowns in the order Strata declares them, each named by its
    field's serialisation alias where it has one."""
    rows = []
    for name, field in Strata.model_fields.items():
        by = field.serialization_alias or name
        groups: dict[str, list[Score]] = {}
        for strata, measured in results:
            if (value := getattr(strata, name)) is not None:
                groups.setdefault(str(value), []).append(measured)
        for group, scores in sorted(groups.items()):
            ks = scores[0].recall.keys()
            multi = [s.full_set for s in scores if s.full_set is not None]
            pointed = [s.pointer for s in scores if s.pointer is not None]
            rows.append(
                Row(
                    by=by,
                    group=group,
                    queries=len(scores),
                    recall={k: fmean(s.recall[k] for s in scores) for k in ks},
                    mrr=fmean(s.reciprocal_rank for s in scores),
                    full_set={k: fmean(f[k] for f in multi) for k in ks} if multi else None,
                    pointer_recall={k: fmean(p[k] for p in pointed) for k in ks} if pointed else None,
                )
            )
    return rows
