"""Synthetic per-query result tables for the P1 analysis, and a reader for the files it writes.

The table is the one the analysis reads (.spec/p1-retrieval-build.md, requirement 14): one row per
query per cell, tab-separated, headed by the field names of the PerQueryRow contract, in files named
per_query*.tsv, each row carrying the contract's schema_version. Levels are the contract's: the
control cell is recursive-json + dense with no breadcrumb and the filter off, and embedded text
exists only for the operation partitions. Each table below is built by hand from a grid and a hit
rule, and the docstring of the fixture that builds it works out what the card's analysis (Addendum
1, items C and D) must report for it. Decision rows are W-GURU queries in their own scope under
bge-small-en-v1.5 whose document has more than 10 operations.
"""

import csv
import math
import random

import pytest

from p1_retrieval import contracts as member_contracts
from p1_retrieval.analysis import run_analysis
from p1_retrieval.contracts import PerQueryRow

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
    }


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
    return AnalysisOutputs(directory)
