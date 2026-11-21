"""Synthetic per-query result tables for the P1 analysis, and a reader for the files it writes.

The table is the one the analysis reads (.spec/p1-retrieval-build.md, requirement 14): one row per
query per cell, tab-separated, headed by the field names of the PerQueryRow contract, in files named
per_query*.tsv, each row carrying the contract's schema_version. Levels are the contract's: the
control cell is recursive-json + dense with no breadcrumb and the filter off, and embedded text
exists only for the operation partitions. Each table below is built by hand from a grid and a hit
rule, and the docstring of the fixture that builds it works out what the card's analysis (Addendum
1, items C and D) must report for it. Decision rows are W-GURU queries in their own scope under
bge-small-en-v1.5 whose document has more than 10 operations.

The per-cell summaries the decision rule and VERDICT.md read (CellSummary, one line of
summaries.jsonl each) are built by cell_summary below, with the breakdowns produced by the scorer's
own report.
"""

import csv
import json
import math
import random
import shutil
import subprocess
from pathlib import Path

import pytest
from _pytest.nodeid import NodeId
from build_once import build_once

from jsonrag_eval.scoring import Score, Strata, report
from p1_retrieval import contracts as member_contracts
from p1_retrieval.analysis import run_analysis
from p1_retrieval.contracts import Cell, CellSummary, Check, PerQueryRow

COLUMNS = (
    "schema_version",
    "partition",
    "embedded_text",
    "breadcrumb",
    "retriever",
    "filter",
    "embedding_model",
    "condition",
    "workload",
    "document",
    "doc_ops",
    "query_id",
    "style",
    "author",
    "hit_at_10",
)

PARTITIONS = ("recursive-json", "operation", "operation+component")
EMBEDDED_TEXTS = {"recursive-json": (None,), "operation": ("full", "terse"), "operation+component": ("full", "terse")}
BREADCRUMBS = ("none", "long")
RETRIEVERS = ("dense", "bm25-default")
FILTERS = ("off", "on")

# The full grid: 8 recursive-json cells (cells 0-7), 16 operation (8-23), 16 operation+component
# (24-39); model B's cells are the last 32.
FULL_GRID = tuple(
    {"partition": partition, "embedded_text": text, "breadcrumb": breadcrumb, "retriever": retriever, "filter": state}
    for partition in PARTITIONS
    for text in EMBEDDED_TEXTS[partition]
    for breadcrumb in BREADCRUMBS
    for retriever in RETRIEVERS
    for state in FILTERS
)

# The card's grid: four retrievers, bm25-default with the filter off only, the other three under
# both filter levels: 7 retriever-filter pairs, so 14 recursive-json cells and 28 for each operation
# partition, 70 in all (model B: 56).
CARD_RETRIEVERS = ("dense", "hybrid", "bm25-ident", "bm25-default")
CARD_GRID = tuple(
    {"partition": partition, "embedded_text": text, "breadcrumb": breadcrumb, "retriever": retriever, "filter": state}
    for partition in PARTITIONS
    for text in EMBEDDED_TEXTS[partition]
    for breadcrumb in BREADCRUMBS
    for retriever in CARD_RETRIEVERS
    for state in FILTERS
    if (retriever, state) != ("bm25-default", "on")
)

# The dense cells of each partition under each filter level: 2 for recursive-json, 4 for each
# operation partition.
DENSE_CELLS = {
    (partition, state): [
        index
        for index, cell in enumerate(FULL_GRID)
        if (cell["partition"], cell["retriever"], cell["filter"]) == (partition, "dense", state)
    ]
    for partition in PARTITIONS
    for state in FILTERS
}

# Workloads are written as the corpus workload ids PerQueryRow takes (w-guru for W-GURU).
DECISION = {"embedding_model": "bge-small-en-v1.5", "condition": "own", "workload": "w-guru"}
STYLES = ("llm", "human")
AUTHORS = ("Claude", "second-author")
HIT = ("false", "true")

# Drawn tables: hit probability 0.95 under dense and hybrid and 0.60 under either BM25 retriever at
# the random effects' centre.
BASE_LOGIT = {
    "bm25-default": math.log(0.60 / 0.40),
    "bm25-ident": math.log(0.60 / 0.40),
    "dense": math.log(0.95 / 0.05),
    "hybrid": math.log(0.95 / 0.05),
}
DOCUMENT_SPREAD = 0.3
QUERY_SPREAD = 0.5


def describe_queries(prefix, document, doc_ops, numbers, **fields):
    """The per-query columns of queries <prefix>-q<number> on one document, decision rows unless
    fields say otherwise. Styles alternate with the number and authors with every second number, so
    both covariates have two levels and are balanced against each other."""
    return [
        {
            **DECISION,
            "document": document,
            "doc_ops": doc_ops,
            "query_id": f"{prefix}-q{number:03d}",
            "style": STYLES[number % 2],
            "author": AUTHORS[number // 2 % 2],
            **fields,
        }
        for number in numbers
    ]


def table_row(cell, query, hit, version):
    return {**cell, **query, "hit_at_10": HIT[hit], "schema_version": version}


def without_filter(cell):
    return (cell["partition"], cell["embedded_text"], cell["breadcrumb"], cell["retriever"])


def logistic(log_odds):
    return 1 / (1 + math.exp(-log_odds))


def drawn_rows(rng, queries, version, grid=FULL_GRID):
    """Rows for every query in every cell of the grid, hits drawn from logit p = base + query effect
    + document effect, with the base of BASE_LOGIT and effects N(0, QUERY_SPREAD) and
    N(0, DOCUMENT_SPREAD). One draw per query and cell without the filter serves both filter levels,
    so in every query the two filter levels have identical hits: the filter has no effect at all."""
    document_effects = {
        document: rng.gauss(0, DOCUMENT_SPREAD) for document in dict.fromkeys(query["document"] for query in queries)
    }
    rows = []
    for query in queries:
        shift = document_effects[query["document"]] + rng.gauss(0, QUERY_SPREAD)
        hits = {
            key: int(rng.random() < logistic(BASE_LOGIT[key[-1]] + shift))
            for key in dict.fromkeys(map(without_filter, grid))
        }
        rows.extend(table_row(cell, query, hits[without_filter(cell)], version) for cell in grid)
    return rows


def small_decision_queries():
    """32 decision queries, numbered 0 to 31, 8 on each of 4 W-GURU documents with 30 operations."""
    return [
        query
        for document in range(4)
        for query in describe_queries("guru", f"guru-doc-{document + 1}", 30, range(8 * document, 8 * document + 8))
    ]


def write_per_query_table(directory, name, rows):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    with path.open("w", newline="", encoding="utf-8") as table:
        writer = csv.DictWriter(table, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


def read_tsv(path):
    with path.open(newline="", encoding="utf-8") as table:
        return list(csv.DictReader(table, delimiter="\t"))


class AnalysisOutputs:
    """What one run wrote beside its tables, read back: level contrasts, pair contrasts and simple
    effects as rows, the model rows keyed by model, the run record keyed by key, and the names of
    every file in the directory."""

    def __init__(self, directory):
        self.directory = directory
        self.files = {path.name for path in directory.iterdir()}
        self.effects = read_tsv(directory / "analysis_effects.tsv")
        self.pairs = read_tsv(directory / "analysis_pairs.tsv")
        self.simple_effects = read_tsv(directory / "analysis_simple_effects.tsv")
        self.models = {row["model"]: row for row in read_tsv(directory / "analysis_models.tsv")}
        self.run = {row["key"]: row["value"] for row in read_tsv(directory / "analysis_run.tsv")}

    def model_rows(self, model):
        return [row for row in self.effects if row["model"] == model]

    def factor_rows(self, model, factor):
        return [row for row in self.effects if (row["model"], row["factor"]) == (model, factor)]

    def level_row(self, model, factor, level):
        (row,) = [row for row in self.factor_rows(model, factor) if row["level"] == level]
        return row

    def pair_rows(self, model, factor, support=None):
        return [
            row
            for row in self.pairs
            if (row["model"], row["factor"]) == (model, factor) and support in (None, row["support"])
        ]

    def simple_effect_rows(self, model):
        return [row for row in self.simple_effects if row["model"] == model]

    def simple_effects_within(self, model, factor, within, at):
        """The simple effects of a factor's levels within one level of another factor, by level."""
        return {
            row["level"]: row
            for row in self.simple_effects
            if (row["model"], row["factor"], row["within"], row["at"]) == (model, factor, within, at)
        }


# Per-cell summaries (summaries.jsonl, read by the decision rule and VERDICT.md). A summary's
# breakdowns are the scorer's own report over two queries on the summary's workload: an llm query
# whose recall is the cell's recall@10 at every k, and a human query whose recall@1 and recall@5
# are the cell's human recall@5 and whose recall@10 is the cell's recall@10. The mean of two equal
# values is exact, so the summary's recall@10 is the literal given, and one workload's row is the
# whole summary. Latency is in seconds, as Timed records it (tests/retrieval/test_retriever_latency.py);
# the filter false-negative rate is a share (orchestrator ruling R23).
PASSED_CHECK = Check(name="every returned id exists", has_passed=True, detail="all 20 returned ids resolve")
INDEXES = {"dense": 1, "hybrid": 2, "bm25-ident": 1, "bm25-default": 1}
RERUNS = {"off": None, "on": 0}
FALSE_NEGATIVES = {"off": None, "on": 0.01}
SPECIFICATIONS = {"w-big": "stripe_spec3.json"}
UNSET = object()


def cell_of(cell_id):
    """The Cell a dotted id names, levels in the order P.E.H.R.F, the embedded text left out where it
    is null (P.H.R.F), as the Cell contract names its id."""
    levels = cell_id.split(".")
    return Cell(
        partition=levels[0],
        embedded_text=levels[1] if len(levels) == 5 else None,
        breadcrumb=levels[-3],
        retriever=levels[-2],
        filter=levels[-1],
    )


def human_query(workload, recall, human_recall):
    """The scored human-style query of one cell on one workload, as described above."""
    return (
        Strata(
            workload=workload,
            style="human",
            quartile=2,
            overlap="above 0.5",
            has_identifier=True,
            author="second-author",
            specification=SPECIFICATIONS.get(workload),
        ),
        Score(
            query=f"{workload}-q002",
            recall={1: human_recall, 5: human_recall, 10: recall},
            full_set=None,
            reciprocal_rank=0.5,
            pointer=None,
        ),
    )


def breakdown_rows(workload, recall, human_recall):
    """The scorer's breakdown rows for one cell on one workload, as described above; with no human
    recall, the llm query alone, so no style=human row exists."""
    specification = SPECIFICATIONS.get(workload)
    llm = (
        Strata(
            workload=workload,
            style="llm",
            quartile=1,
            overlap="0 to 0.2",
            has_identifier=False,
            author="Claude",
            specification=specification,
        ),
        Score(
            query=f"{workload}-q001",
            recall={1: recall, 5: recall, 10: recall},
            full_set=None,
            reciprocal_rank=1.0,
            pointer={1: True, 5: True, 10: True},
        ),
    )
    scored = [llm] if human_recall is None else [llm, human_query(workload, recall, human_recall)]
    return tuple(report(scored))


def cell_summary(
    version,
    cell,
    *,
    recall=0.80,
    human_recall=0.20,
    tokens=400.0,
    p95=0.05,
    false_negative=UNSET,
    checks=(PASSED_CHECK,),
    stage="grid",
    workload="w-guru",
    condition="own",
    decisive=True,
    model="bge-small-en-v1.5",
    indexes=None,
    segments=100,
):
    """One CellSummary: a decision-set grid row on W-GURU under bge-small-en-v1.5 unless told
    otherwise. The cell is a Cell or its dotted id; a filter-on cell has a false-negative rate of 1
    percent and no rerun, a filter-off cell neither; the index count follows the retriever."""
    cell = cell_of(cell) if isinstance(cell, str) else cell
    return CellSummary(
        schema_version=version,
        cell=cell,
        embedding_model=model,
        stage=stage,
        workload=workload,
        condition=condition,
        is_decisive=decisive,
        breakdowns=breakdown_rows(workload, recall, human_recall),
        injected_tokens=tokens,
        latency_p50=0.01,
        latency_p95=p95,
        filter_false_negative_rate=FALSE_NEGATIVES[cell.filter] if false_negative is UNSET else false_negative,
        reruns=RERUNS[cell.filter],
        checks=checks,
        indexes=INDEXES[cell.retriever] if indexes is None else indexes,
        segments=segments,
        truncated_share=None,
        window=None,
        oversized=None,
    )


def pytest_collection_modifyitems(config, items):
    """Under --dist=loadgroup, suffix each xdist_group test's node id with its group, as xdist's worker does
    (xdist/remote.py). pytest 9.2 keeps the id in Node._id, not the _nodeid xdist 3.8.0 rewrites, so without
    this the groups below never pin a module's tests to one worker and every worker rebuilds the module's R
    and scratch runs (#78)."""
    if not getattr(config.option, "loadgroup", False):
        return
    for item in items:
        groups = sorted({str(mark.args[0]) for mark in item.iter_markers("xdist_group") if mark.args})
        if groups:
            grouped = NodeId.parse(item.nodeid)
            object.__setattr__(grouped, "_str_cache", f"{item.nodeid}@{'_'.join(groups)}")
            item._id = grouped


def pytest_generate_tests(metafunc):
    """A test taking `member_contract` runs once per contract the P1 member lists: its own list,
    outside the harness's frozen tier."""
    if "member_contract" in metafunc.fixturenames:
        metafunc.parametrize(
            "member_contract",
            member_contracts.CONTRACTS,
            ids=[contract.__name__ for contract in member_contracts.CONTRACTS],
        )


@pytest.fixture
def member_payloads(read_version):
    """One valid JSON-shaped payload per contract the P1 member lists, keyed by the contract."""
    return {
        PerQueryRow: {
            "schema_version": read_version(PerQueryRow),
            "partition": "operation",
            "embedded_text": "full",
            "breadcrumb": "none",
            "retriever": "dense",
            "filter": "off",
            "embedding_model": "bge-small-en-v1.5",
            "condition": "own",
            "workload": "w-guru",
            "document": "guru-doc-1",
            "doc_ops": 30,
            "query_id": "guru-q001",
            "style": "llm",
            "author": "Claude",
            "hit_at_10": True,
        },
        CellSummary: json.loads(
            cell_summary(
                read_version(CellSummary),
                "operation.full.long.dense.on",
                recall=0.85,
                human_recall=0.60,
                tokens=425.0,
                p95=0.08,
            ).model_dump_json()
        ),
    }


@pytest.fixture(name="build_summary", scope="session")
def build_summary_fixture(read_version):
    """cell_summary at the code's CellSummary version, for tests: build_summary(cell, **measures)."""
    version = read_version(CellSummary)

    def build(cell, **measures):
        return cell_summary(version, cell, **measures)

    return build


@pytest.fixture(name="cell_of", scope="session")
def cell_of_fixture():
    """cell_of, for tests: the Cell a dotted id names."""
    return cell_of


@pytest.fixture(scope="session")
def table_version(read_version):
    """The schema_version the code declares for the per-query row: a table written at it reads."""
    return read_version(PerQueryRow)


@pytest.fixture(name="describe_queries", scope="session")
def describe_queries_fixture():
    """describe_queries, for tests: the per-query columns of a document's queries."""
    return describe_queries


@pytest.fixture(name="drawn_rows", scope="session")
def drawn_rows_fixture():
    """drawn_rows, for tests: grid rows with seeded hits and a filter without effect."""
    return drawn_rows


@pytest.fixture(name="card_grid", scope="session")
def card_grid_fixture():
    """CARD_GRID, for tests: the grid with bm25-default under the filter off only."""
    return CARD_GRID


@pytest.fixture(name="write_per_query_table", scope="session")
def write_per_query_table_fixture():
    """write_per_query_table, for tests: writes rows as a per_query table in a directory."""
    return write_per_query_table


@pytest.fixture(name="read_analysis_outputs", scope="session")
def read_analysis_outputs_fixture():
    """AnalysisOutputs, for tests: reads what a run wrote beside its tables."""
    return AnalysisOutputs


@pytest.fixture(scope="session")
def singular_rows(table_version):
    """Table S: 32 decision queries x 40 cells = 1,280 rows (model B: 1,024). Query n hits in cell c
    when (n + c) mod 4 < 2. Every cell then hits for exactly half the queries, every style and author
    in exactly half its rows, and every query in exactly half its cells, within each partition too
    (blocks of 8, 16 and 16 cells), and every document alike. The fixed effects are all zero and
    nothing separates, so every optimizer reaches the same fixed effects; there is no variance
    between queries or between documents for a random effect to take, so the first fit is
    singular."""
    return [
        table_row(cell, query, int((number + index) % 4 < 2), table_version)
        for number, query in enumerate(small_decision_queries())
        for index, cell in enumerate(FULL_GRID)
    ]


@pytest.fixture(scope="session")
def bootstrap_rows(table_version):
    """Table B: 32 decision queries x 40 cells = 1,280 rows. bm25-default never hits; under dense each
    query hits in exactly half the dense cells of each partition under each filter level (1 of 2 for
    recursive-json, 2 of 4 for each operation partition), drawn by a seeded shuffle. In every query
    and in either model, over all rows or over the filter-off rows alone, dense hits in half its
    cells and bm25-default in none, so the paired retriever contrast of bm25-default against dense is
    -0.5 in every query; the other factors' contrasts differ from query to query."""
    rng = random.Random(3104)
    rows = []
    for query in small_decision_queries():
        hit_cells = {index for cells in DENSE_CELLS.values() for index in rng.sample(cells, len(cells) // 2)}
        rows.extend(
            table_row(cell, query, int(index in hit_cells), table_version) for index, cell in enumerate(FULL_GRID)
        )
    return rows


@pytest.fixture(scope="session")
def regular_run(tmp_path_factory, table_version):
    """Table R, run once with no seed argument: 10 W-GURU documents with 21 to 30 operations x 12
    queries = 120 queries x 40 cells = 4,800 rows (model B: 3,840), documents 1-5 in
    per_query_a.tsv and 6-10 in per_query_b.tsv. Hits are drawn_rows': the retriever has a large
    effect, 0.60 under bm25-default against 0.95 under dense at the centre, and the filter none."""

    def build():
        rng = random.Random(2906)
        directory = tmp_path_factory.mktemp("regular")
        halves = {"per_query_a.tsv": range(0, 5), "per_query_b.tsv": range(5, 10)}
        for name, documents in halves.items():
            queries = [
                query
                for document in documents
                for query in describe_queries(
                    "guru", f"guru-doc-{document + 1:02d}", 21 + document, range(12 * document + 1, 12 * document + 13)
                )
            ]
            write_per_query_table(directory, name, drawn_rows(rng, queries, table_version))
        run_analysis(directory)
        return str(directory)

    return AnalysisOutputs(Path(build_once(tmp_path_factory, "p1-regular-run", build)))


# R code printing, one per line, the package libraries R searches besides its base library.
LIBRARIES_BESIDE_THE_BASE = 'cat(setdiff(normalizePath(.libPaths()), normalizePath(.Library)), sep = "\\n")'

# The environment variables naming R's start-up files. Each is pointed at an empty file so that no
# user or site start-up file can put the real libraries back on R's search path.
R_START_UP_FILES = ("R_ENVIRON", "R_ENVIRON_USER", "R_PROFILE", "R_PROFILE_USER")


@pytest.fixture(scope="session")
def installed_r_packages():
    """Every installed R package by name, read once: starting R to list the libraries costs seconds a
    test, and the list never changes in a run."""
    listed = subprocess.run(
        [shutil.which("Rscript"), "-e", LIBRARIES_BESIDE_THE_BASE],
        capture_output=True,
        text=True,
        check=True,
    )
    libraries = [Path(line) for line in listed.stdout.splitlines()]
    return {package.name: package for library in reversed(libraries) for package in library.iterdir()}


@pytest.fixture
def r_library_without(tmp_path, monkeypatch, installed_r_packages):
    """Make R see every installed package except the ones named, with Rscript still on the path. Shared
    by the R presence check's tests and the card entry point's R refusal tests."""
    installed = installed_r_packages
    empty_file = tmp_path / "empty"
    empty_file.write_text("")

    def without(*hidden):
        library = tmp_path / "library"
        library.mkdir()
        kept = {name: package for name, package in installed.items() if name not in hidden}
        for name, package in kept.items():
            (library / name).symlink_to(package)
        monkeypatch.setenv("R_LIBS_USER", str(library))
        monkeypatch.setenv("R_LIBS_SITE", str(library))
        monkeypatch.delenv("R_LIBS", raising=False)
        for variable in R_START_UP_FILES:
            monkeypatch.setenv(variable, str(empty_file))

    return without
