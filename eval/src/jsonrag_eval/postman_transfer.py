"""The Postman transfer test of the generalization spec (requirements 29 and 33), in the real-data tier: the 200 queries
of w-pm, each ranked over its own collection and scored on recall@10.

    uv run python -m jsonrag_eval.postman_transfer --corpus DIR --metaschema FILE --cache DIR --output DIR

Requirement 29 compares the hand-written reference mapping with the mapping `jsonrag.derive` writes from the collections,
scored as written. Requirement 33 re-tests three OpenAPI findings on the derived mapping, free, with the local embedder:
hybrid against dense (F3), a breadcrumb against none (F4), and the view numbers of requirement 6. Every embedding is
local, so the Twitter collection never leaves the machine. Each arm is built once and answers both rankings; its rows are
appended to `rows.jsonl` as it ends, and `comparisons.tsv` is written from them. The rows hold query ids and numbers only.

The rules are fixed here, before any arm runs. Derived passes against the reference when its recall@10 is not more than 3
points below; a finding that "X does not help" held when X is not more than 3 points above; a view number moves only
when another number is at least 3 points above the derived one (the margin of P1's "inert").
"""

import argparse
import json
import statistics
import time
from collections import defaultdict
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

import numpy as np
from pydantic import JsonValue

from jsonrag import derive, retriever
from jsonrag.adapter import Adapter
from jsonrag.mapping import Mapping, load_mapping
from jsonrag.matching import Ranking
from jsonrag.metaschema import load_metaschema
from jsonrag.pointers import escape
from jsonrag.render import Renderer
from jsonrag.retriever import Retriever, load_default_embedder
from jsonrag.validation import DocumentRefused
from jsonrag.views import write_views
from jsonrag_eval.queries import CORPUS, Query, load_queries

REFERENCE = Path(__file__).parents[2] / "corpus" / "annotations" / "w-pm" / "hand_mapping.json"
COLLECTION_SUFFIX = ".postman_collection.json"
# The two collections the metaschema refuses as written (spec Verification): no sample, and built with their proposed fixes.
REFUSED = ("Krusty84__Teamcenter_REST_API", "decodableco__decodable-apis")
K = 10
MARGIN = 0.03
BOOTSTRAPS = 10_000
SEED = 20261204
# A threshold no unit's prose reaches, so that derive gives the unit type one short view.
NEVER = 10**6
RANKINGS: tuple[Ranking, ...] = ("hybrid", "dense")


class Arm(NamedTuple):
    """One mapping, as written by hand, as derived, or as derived with other numbers and a breadcrumb."""

    name: str
    mapping: Path | None = None
    words: int | None = None
    tokens: int | None = None
    is_breadcrumb: bool = False


ARMS = (
    Arm("reference", mapping=REFERENCE),
    Arm("derived"),
    Arm("derived-short-64", words=NEVER, tokens=64),
    Arm("derived-short-128", words=NEVER, tokens=128),
    Arm("derived-breadcrumb", is_breadcrumb=True),
    Arm("derived-short-32", words=NEVER, tokens=32),
)


def list_collections(corpus: Path) -> list[Path]:
    return sorted((corpus / "w-pm").glob(f"*{COLLECTION_SUFFIX}"))


def index_requests(items: Sequence[JsonValue], pointer: str = "/item", folders: tuple[str, ...] = ()) -> dict[str, str]:
    """The pointer of each request of a collection by its gold key (eval/corpus/README.md): its id when it has one, else
    its folder names and its own, joined by `/`, each with `~` and `/` escaped as in a pointer."""
    found: dict[str, str] = {}
    for position, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        where = f"{pointer}/{position}"
        name = str(item.get("name", ""))
        if isinstance(item.get("item"), list):
            found |= index_requests(item["item"], f"{where}/item", (*folders, name))
        elif "request" in item:
            key = item.get("id") or "/".join(escape(part) for part in (*folders, name))
            found[str(key)] = where
    return found


@contextmanager
def patched_numbers(words: int | None, tokens: int | None) -> Iterator[None]:
    """derive's two view numbers, replaced for the block: the screen moves them without moving the command."""
    before = derive.PROSE_UNIT_WORDS, derive.SHORT_VIEW_TOKENS
    derive.PROSE_UNIT_WORDS = words if words is not None else before[0]
    derive.SHORT_VIEW_TOKENS = tokens if tokens is not None else before[1]
    try:
        yield
    finally:
        derive.PROSE_UNIT_WORDS, derive.SHORT_VIEW_TOKENS = before


def write_breadcrumb(renderer: Renderer, pointer: str) -> str:
    """P1's long breadcrumb for a request: the collection's title, the names of the units around it, its own name and
    its pointer, joined by ` > `."""
    names = []
    unit = renderer.units[pointer]
    while unit is not None:
        names.append(unit.display_name)
        parent = unit.parent.partition("#")[2] if unit.parent else None
        unit = renderer.units.get(parent) if parent is not None else None
    document = renderer.document
    info = document.get("info") if isinstance(document, dict) else None
    title = info.get("name") if isinstance(info, dict) else None
    return " > ".join(filter(None, (title, *reversed(names), pointer)))


@contextmanager
def breadcrumbed() -> Iterator[None]:
    """Every view text the retriever embeds, with the breadcrumb in front of it, for the block."""
    original = retriever.write_views

    def write(renderer: Renderer, pointer: str) -> tuple[str, ...]:
        crumb = write_breadcrumb(renderer, pointer)
        return tuple(f"{crumb}\n{text}" for text in write_views(renderer, pointer))

    retriever.write_views = write
    try:
        yield
    finally:
        retriever.write_views = original


def write_derived(arm: Arm, metaschema: Path, samples: Sequence[Path], directory: Path) -> Path:
    """The mapping derive writes for the arm, once: a file that is there from an earlier run is the one that was written."""
    output = directory / f"{arm.name}.mapping.json"
    if not output.exists():
        with patched_numbers(arm.words, arm.tokens):
            derive.write_mapping(str(metaschema), samples, output)
    return output


def make_class(metaschema: Path, mapping: Mapping) -> type[Retriever]:
    """The class codegen would write for the metaschema and this mapping, without writing a file."""

    class PostmanRetriever(Retriever):
        pass

    PostmanRetriever.metaschema = load_metaschema(str(metaschema), Path.cwd())
    PostmanRetriever.adapter = Adapter(mapping)
    return PostmanRetriever


def build(cls: type[Retriever], path: Path, cache: Path) -> tuple[Retriever, int]:
    """The collection built, and how many fixes it took: none for 18 of the 20, the fixes the refusal proposes for the
    other two."""
    embedder = load_default_embedder()
    try:
        return cls(path, embedder=embedder, cache_directory=cache), 0
    except DocumentRefused as refusal:
        fixes = [failure.fix for failure in refusal.failures if failure.fix is not None]
        if not fixes:
            raise
        return cls(path, embedder=embedder, cache_directory=cache, fixes=fixes), len(fixes)


def score_collection(
    built: Retriever, requests: dict[str, str], queries: Sequence[Query], ranking: Ranking
) -> dict[str, float]:
    """recall@10 of each query: the share of its gold requests among the top 10 units. A gold key that names no request
    of the collection is an error, never a miss."""
    built._ranking = ranking  # one build answers both rankings; the constructor is the only public way to set it
    recall = {}
    for query in queries:
        gold = {requests[op.path] for op in query.gold}
        top = {pointer for result in built.retrieve(query.text).results[:K] for pointer in result.pointers}
        recall[query.id] = len(gold & top) / len(gold)
    return recall


def run_arm(arm: Arm, metaschema: Path, corpus: Path, cache: Path, directory: Path) -> dict[Ranking, dict[str, float]]:
    """The arm's recall@10 per query under each ranking, over the 200 queries."""
    samples = [path for path in list_collections(corpus) if not path.name.startswith(REFUSED)]
    mapping_path = arm.mapping or write_derived(arm, metaschema, samples, directory)
    cls = make_class(metaschema, load_mapping(mapping_path))
    by_document: defaultdict[str, list[Query]] = defaultdict(list)
    for query in load_queries("w-pm", corpus):
        by_document[query.doc].append(query)
    recall: dict[Ranking, dict[str, float]] = {ranking: {} for ranking in RANKINGS}
    for document, queries in sorted(by_document.items()):
        path = corpus / "w-pm" / document
        requests = index_requests(json.loads(path.read_text(encoding="utf-8"))["item"])
        with breadcrumbed() if arm.is_breadcrumb else patched_numbers(None, None):
            built, fixes = build(cls, path, cache)
        for ranking in RANKINGS:
            recall[ranking] |= score_collection(built, requests, queries, ranking)
        hybrid = statistics.fmean(recall["hybrid"][query.id] for query in queries)
        print(
            f"{arm.name}: {document} {len(queries)} queries, {fixes} fixes, hybrid recall@10 {hybrid:.2f}", flush=True
        )
    return recall


class Comparison(NamedTuple):
    name: str
    first: tuple[str, Ranking]
    second: tuple[str, Ranking]
    rule: str


COMPARISONS = (
    Comparison("derived against reference (requirement 29)", ("derived", "hybrid"), ("reference", "hybrid"), "pass"),
    Comparison("hybrid against dense, derived (F3)", ("derived", "hybrid"), ("derived", "dense"), "no-help"),
    Comparison("hybrid against dense, reference (F3)", ("reference", "hybrid"), ("reference", "dense"), "no-help"),
    Comparison(
        "breadcrumb against none, hybrid (F4)", ("derived-breadcrumb", "hybrid"), ("derived", "hybrid"), "no-help"
    ),
    Comparison("breadcrumb against none, dense (F4)", ("derived-breadcrumb", "dense"), ("derived", "dense"), "no-help"),
    Comparison("short view 64 against three views", ("derived-short-64", "hybrid"), ("derived", "hybrid"), "moves"),
    Comparison("short view 128 against three views", ("derived-short-128", "hybrid"), ("derived", "hybrid"), "moves"),
    Comparison("short view 32 against three views", ("derived-short-32", "hybrid"), ("derived", "hybrid"), "moves"),
)


def judge(rule: str, difference: float) -> str:
    """The verdict of a comparison, from the first arm's recall less the second's. `pass`: the first is not more than 3
    points below. `no-help`: the first, which adds something, is not more than 3 points above, so the finding held.
    `moves`: the first is at least 3 points above, so the second's view number moves."""
    if rule == "pass":
        return "pass" if difference >= -MARGIN else "fail"
    if rule == "no-help":
        return "held" if difference <= MARGIN else "did not hold"
    return "moves" if difference >= MARGIN else "stays"


def compare(first: dict[str, float], second: dict[str, float]) -> tuple[float, float, float]:
    """The difference of the means in recall, and its 95% interval over queries resampled in pairs."""
    ids = sorted(first)
    paired = np.array([first[query] - second[query] for query in ids])
    generator = np.random.default_rng(SEED)
    means = paired[generator.integers(0, len(ids), (BOOTSTRAPS, len(ids)))].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return float(paired.mean()), float(low), float(high)


def read_rows(path: Path) -> dict[str, dict[Ranking, dict[str, float]]]:
    rows = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()) if path.exists() else ()
    return {row["arm"]: row["recall"] for row in rows}


def write_comparisons(rows: dict[str, dict[Ranking, dict[str, float]]], output: Path) -> None:
    lines = ["comparison\tfirst\tsecond\tfirst_recall\tsecond_recall\tdifference_points\tci_low\tci_high\tverdict"]
    for item in COMPARISONS:
        (first_arm, first_ranking), (second_arm, second_ranking) = item.first, item.second
        if first_arm not in rows or second_arm not in rows:
            continue
        first, second = rows[first_arm][first_ranking], rows[second_arm][second_ranking]
        difference, low, high = compare(first, second)
        lines.append(
            "\t".join(
                [
                    item.name,
                    f"{first_arm}.{first_ranking}",
                    f"{second_arm}.{second_ranking}",
                    f"{statistics.fmean(first.values()):.4f}",
                    f"{statistics.fmean(second.values()):.4f}",
                    f"{100 * difference:+.2f}",
                    f"{100 * low:+.2f}",
                    f"{100 * high:+.2f}",
                    judge(item.rule, difference),
                ]
            )
        )
    (output / "comparisons.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m jsonrag_eval.postman_transfer", description=__doc__.split("\n")[0])
    parser.add_argument("--corpus", type=Path, default=CORPUS, help="the built corpus (eval/corpus/data)")
    parser.add_argument("--metaschema", type=Path, required=True, help="the Postman 2.1 metaschema file")
    parser.add_argument("--cache", type=Path, required=True, help="the embedding cache directory, local")
    parser.add_argument("--output", type=Path, required=True, help="where rows.jsonl, comparisons.tsv and mappings go")
    parser.add_argument("--arms", nargs="*", default=[arm.name for arm in ARMS], help="the arms to run, in order")
    arguments = parser.parse_args()
    arguments.output.mkdir(parents=True, exist_ok=True)
    rows_path = arguments.output / "rows.jsonl"
    done = read_rows(rows_path)
    for arm in (arm for arm in ARMS if arm.name in arguments.arms and arm.name not in done):
        started = time.monotonic()
        recall = run_arm(arm, arguments.metaschema, arguments.corpus, arguments.cache, arguments.output)
        seconds = round(time.monotonic() - started)
        with rows_path.open("a", encoding="utf-8") as rows:
            rows.write(json.dumps({"arm": arm.name, "seconds": seconds, "recall": recall}) + "\n")
        means = ", ".join(f"{ranking} {statistics.fmean(recall[ranking].values()):.4f}" for ranking in RANKINGS)
        print(f"{arm.name} done in {seconds} s: recall@10 {means}", flush=True)
    write_comparisons(read_rows(rows_path), arguments.output)


if __name__ == "__main__":
    main()
