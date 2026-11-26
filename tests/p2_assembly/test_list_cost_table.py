"""Stage 2a's list cost (.spec/p2-assembly-card.md, Behaviour 10; requirement 78; Addendum 1, Data flow: list cost;
ticket #63 criteria 1 to 4).

List cost ranks each query's own document under both configurations P1 carried, operation.terse.long.hybrid.off and
operation.multi-view.none.dense.off, and sums the o200k_base tokens of the top 5, 10 and 20 operations as each 2b cell
renders them. Retrieval does not pool operations across documents. The table has one row per workload,
configuration, 2b cell and k: how many lists, how many hold a render with no text (none here; how the statistics treat
one is tests/p2_assembly/test_list_cost_statistics.py's), how many are shorter than k, then mean, p95 and the shares above 4,000 and above 8,000 tokens over every list, a short
list summed as it is, and the same four over the full-length lists alone. Means and p95s are whole numbers, shares
carry 4 decimals and a statistic over no list is an empty field. Shares are compared to within 0.0001.

ListCost is given a fresh embedding cache directory under the test's temporary root and the hash embedder in place of
bge-small, so no model is loaded and no vector reaches the user's cache; nothing here reads what a model ranks, only that
each query's list is drawn from its own document. The cells are the five fixed 2b
cells and the three candidates, every cell a run without a plan renders under.

Three hand documents are measured for W-GURU in this order, each with one query, each prepared, measured and released
in turn, as stage 2a does:
- five.json: five operations, each with a description of 1,000 words of "hello". Its list is full-length at k = 5 and
  short at 10 and 20, and holds all five operations at every k.
- two.json: two operations, each with a description of 10,000 words of "hello": short at every k.
- one.json: one operation with no description: short at every k.
"hello" is one o200k_base token as a word (1,500 of them are 1,500 tokens, as tests/p2_assembly/test_stage_2a_tables.py
states), and an operation's own description is kept under every policy and serialisation (that file's
getKennelHistory). Each operation's structure around its description (operationId, path, one 200 response) is taken
to add fewer than 400 tokens in any cell. So five.json's list lies between 5,000 and 7,000 tokens, two.json's between
20,000 and 20,800, and one.json's between 1 and 399. Over every list, 2 of 3 are above 4,000 and 1 of 3 above 8,000;
the mean lies between 8,333 and 9,400, while the median, five.json's total, is below 7,000. Over the full-length lists
alone, at k = 5 only five.json's, both shares are its own: above 4,000 and not above 8,000, and its mean and p95 are
its total. Had retrieval pooled the documents, two.json's top 5 would be drawn from seven operations and be
full-length, and one.json's would be full-length and above 4,000.

Which ranking the configurations make inside a document is not asserted: every list here holds its whole document, or
exactly the five operations five.json has.
"""

import copy
from types import SimpleNamespace

import pytest

from jsonrag.openapi import OpenApiAdapter
from jsonrag_eval.queries import GoldOp, Query
from p2_assembly.list_cost import ListCost
from p2_assembly.plan_2b import Cell

WORKLOAD = "w-guru"
CONFIGURATIONS = ("operation.terse.long.hybrid.off", "operation.multi-view.none.dense.off")
CELLS = [
    Cell("inline-stub", "minified"),
    Cell("pointers", "minified"),
    Cell("budgeted-1k", "minified"),
    Cell("inline-stub", "pretty"),
    Cell("inline-stub", "unquoted"),
    Cell("inline-stub", "ts-like"),
    Cell("inline-stub", "yaml"),
    Cell("inline-stub", "flat-paths"),
]
KS = (5, 10, 20)
HEADER = [
    "workload",
    "configuration",
    "policy",
    "serialisation",
    "k",
    "lists",
    "over_cap_lists",
    "short_lists",
    "mean",
    "p95",
    "share_above_4000",
    "share_above_8000",
    "full_mean",
    "full_p95",
    "full_share_above_4000",
    "full_share_above_8000",
    "unwritten_lists",
]
FULL_COLUMNS = ["full_mean", "full_p95", "full_share_above_4000", "full_share_above_8000"]
SHARE = 0.0001
GROUPS = [(configuration, cell.policy, cell.serialisation) for configuration in CONFIGURATIONS for cell in CELLS]


HELLO_1000 = " ".join(["hello"] * 1000)
HELLO_10000 = " ".join(["hello"] * 10000)

FIVE_NAME = "five.json"
TWO_NAME = "two.json"
ONE_NAME = "one.json"

FIVE = {
    "openapi": "3.0.3",
    "info": {"title": "Five kennel reports", "version": "1.0.0"},
    "paths": {
        "/reports/one": {
            "get": {
                "operationId": "getReportOne",
                "description": HELLO_1000,
                "responses": {"200": {"description": "Done"}},
            }
        },
        "/reports/two": {
            "get": {
                "operationId": "getReportTwo",
                "description": HELLO_1000,
                "responses": {"200": {"description": "Done"}},
            }
        },
        "/reports/three": {
            "get": {
                "operationId": "getReportThree",
                "description": HELLO_1000,
                "responses": {"200": {"description": "Done"}},
            }
        },
        "/reports/four": {
            "get": {
                "operationId": "getReportFour",
                "description": HELLO_1000,
                "responses": {"200": {"description": "Done"}},
            }
        },
        "/reports/five": {
            "get": {
                "operationId": "getReportFive",
                "description": HELLO_1000,
                "responses": {"200": {"description": "Done"}},
            }
        },
    },
}
TWO = {
    "openapi": "3.0.3",
    "info": {"title": "Two kennel archives", "version": "1.0.0"},
    "paths": {
        "/archives/old": {
            "get": {
                "operationId": "getOldArchive",
                "description": HELLO_10000,
                "responses": {"200": {"description": "Done"}},
            }
        },
        "/archives/new": {
            "get": {
                "operationId": "getNewArchive",
                "description": HELLO_10000,
                "responses": {"200": {"description": "Done"}},
            }
        },
    },
}
ONE = {
    "openapi": "3.0.3",
    "info": {"title": "One kennel list", "version": "1.0.0"},
    "paths": {"/kennels": {"get": {"operationId": "listKennels", "responses": {"200": {"description": "Done"}}}}},
}

SHAS = {
    FIVE_NAME: "1f0e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f0",
    TWO_NAME: "2e1f0d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f1",
    ONE_NAME: "3d2e1f0c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f2",
}


def query(query_id, name, text, path):
    """A W-GURU llm query on one hand document, its gold operation GET path."""
    return Query(
        id=query_id,
        workload=WORKLOAD,
        doc=name,
        style="llm",
        text=text,
        gold=(GoldOp(method="GET", path=path, files=(name,), equivalents=()),),
        gold_pointer=None,
        author="annotator-1",
        scope=(name,),
        quartile=1,
    )


def lists_document(spec, name, queries):
    """What list cost needs of one hand document: its name, its unit graph and its queries."""
    graph = OpenApiAdapter().build(copy.deepcopy(spec), name, SHAS[name])
    return SimpleNamespace(name=name, graph=graph, queries=queries)


def hash_embedded_cost(make_hash_embedder, cache):
    """A ListCost over the cells that embeds with the hash embedder into the cache directory given."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("p2_assembly.list_cost.LocalEmbedder", make_hash_embedder)
        return ListCost(CELLS, cache=cache)


def measure_documents(cost, documents):
    """Each document prepared, its queries measured and the document released, in the order given."""
    progress = []
    for lists in documents:
        cost.prepare(lists)
        for each in lists.queries:
            cost.measure(WORKLOAD, lists, each, progress.append)
        cost.release(lists)


@pytest.fixture(scope="module")
def measured_cost(tmp_path_factory, make_hash_embedder):
    """ListCost over five.json, two.json and one.json, one query each, in that order."""
    cost = hash_embedded_cost(make_hash_embedder, tmp_path_factory.mktemp("embeddings"))
    measure_documents(
        cost,
        [
            lists_document(
                FIVE, FIVE_NAME, [query("guru-9001", FIVE_NAME, "which call reads the first report", "/reports/one")]
            ),
            lists_document(
                TWO, TWO_NAME, [query("guru-9002", TWO_NAME, "which call reads the old archive", "/archives/old")]
            ),
            lists_document(ONE, ONE_NAME, [query("guru-9003", ONE_NAME, "which call lists the kennels", "/kennels")]),
        ],
    )
    return cost


@pytest.fixture(scope="module")
def list_cost_table(measured_cost, read_table):
    """The list cost table of the three documents: its header and records."""
    return read_table(measured_cost.table())


@pytest.fixture(scope="module")
def rows(list_cost_table):
    """The table's records by (configuration, policy, serialisation, k)."""
    _, records = list_cost_table
    return {
        (record["configuration"], record["policy"], record["serialisation"], int(record["k"])): record
        for record in records
    }


def test_list_cost_table_header_names_the_list_and_both_sets_of_statistics(list_cost_table):
    header, _ = list_cost_table
    assert header == HEADER


def test_list_cost_table_has_one_row_per_configuration_2b_cell_and_k(list_cost_table):
    _, records = list_cost_table
    assert sorted(
        (record["workload"], record["configuration"], record["policy"], record["serialisation"], int(record["k"]))
        for record in records
    ) == sorted((WORKLOAD, *group, k) for group in GROUPS for k in KS)


def test_list_cost_table_counts_every_querys_list_and_none_over_the_cap(list_cost_table):
    _, records = list_cost_table
    assert {(float(record["lists"]), float(record["over_cap_lists"])) for record in records} == {(3.0, 0.0)}


def test_list_cost_table_counts_the_short_lists_per_k(list_cost_table):
    # Requirement 78: five.json's list is full-length at k = 5 only; two.json's and one.json's are short at every k.
    _, records = list_cost_table
    assert {(int(record["k"]), float(record["short_lists"])) for record in records} == {
        (5, 2.0),
        (10, 3.0),
        (20, 3.0),
    }


def test_list_cost_shares_above_4000_and_8000_count_every_list_short_ones_included(rows):
    columns = ("share_above_4000", "share_above_8000")
    assert {(key, column): float(rows[key][column]) for key in rows for column in columns} == pytest.approx(
        {
            **{(key, "share_above_4000"): 2 / 3 for key in rows},
            **{(key, "share_above_8000"): 1 / 3 for key in rows},
        },
        abs=SHARE,
    )


def test_list_cost_mean_is_the_mean_of_every_lists_total(rows):
    # (5,000 + 20,000 + 1) / 3 is above 8,333; (7,000 + 20,800 + 399) / 3 is below 9,400; the median is below 7,000.
    assert {8333.0 < float(record["mean"]) < 9400.0 for record in rows.values()} == {True}


def test_list_cost_mean_sums_a_short_list_as_it_is_at_every_k(rows):
    # Every list holds its whole document at every k, so its total, and the mean, is the same at 5, 10 and 20.
    assert {group: len({rows[(*group, k)]["mean"] for k in KS}) for group in GROUPS} == dict.fromkeys(GROUPS, 1)


def test_list_cost_p95_reads_the_same_lists_at_every_k(rows):
    assert {group: len({rows[(*group, k)]["p95"] for k in KS}) for group in GROUPS} == dict.fromkeys(GROUPS, 1)


def test_list_cost_full_length_shares_leave_the_short_lists_out(rows):
    # At k = 5 only five.json's list is full-length: above 4,000, not above 8,000.
    assert {
        (group, column): float(rows[(*group, 5)][column])
        for group in GROUPS
        for column in ("full_share_above_4000", "full_share_above_8000")
    } == pytest.approx(
        {
            **{(group, "full_share_above_4000"): 1.0 for group in GROUPS},
            **{(group, "full_share_above_8000"): 0.0 for group in GROUPS},
        },
        abs=SHARE,
    )


def test_list_cost_full_length_mean_and_p95_are_the_one_full_lists_total(rows):
    full = [rows[(*group, 5)] for group in GROUPS]
    assert {
        (5000.0 < float(record["full_mean"]) < 7000.0, record["full_p95"] == record["full_mean"]) for record in full
    } == {(True, True)}


@pytest.mark.parametrize("k", [pytest.param(10, id="k-10"), pytest.param(20, id="k-20")])
def test_list_cost_full_length_statistics_over_no_full_list_are_empty(k, rows):
    assert {rows[(*group, k)][column] for group in GROUPS for column in FULL_COLUMNS} == {""}


@pytest.mark.parametrize(
    ("k", "is_short"),
    [
        pytest.param(5, [False, True, True], id="k-5-five-operations-fill-the-list"),
        pytest.param(10, [True, True, True], id="k-10-every-list-short"),
        pytest.param(20, [True, True, True], id="k-20-every-list-short"),
    ],
)
def test_list_of_a_document_with_fewer_operations_than_k_is_short(k, is_short, measured_cost):
    assert {
        (configuration, cell): sorted(entry.is_short for entry in entries)
        for (_, configuration, cell, list_k), entries in measured_cost.lists.items()
        if list_k == k
    } == {(configuration, cell): is_short for configuration in CONFIGURATIONS for cell in CELLS}


def test_query_list_is_ranked_within_its_own_document(measured_cost):
    # one.json's list holds its one small operation at every k; pooled with the documents before it, it would hold
    # operations of 1,000 words and more.
    assert {key: 0 < min(entry.tokens for entry in entries) < 1000 for key, entries in measured_cost.lists.items()} == {
        (WORKLOAD, configuration, cell, k): True for configuration in CONFIGURATIONS for cell in CELLS for k in KS
    }


@pytest.fixture(scope="module")
def warmed_cost(tmp_path_factory, make_hash_embedder):
    """ListCost over one.json with two queries: the document prepared and its first query measured, the second left
    for the test."""
    lists = lists_document(
        ONE,
        ONE_NAME,
        [
            query("guru-9004", ONE_NAME, "which call lists the kennels", "/kennels"),
            query("guru-9005", ONE_NAME, "show every kennel", "/kennels"),
        ],
    )
    cost = hash_embedded_cost(make_hash_embedder, tmp_path_factory.mktemp("embeddings"))
    cost.prepare(lists)
    progress = []
    cost.measure(WORKLOAD, lists, lists.queries[0], progress.append)
    return SimpleNamespace(cost=cost, lists=lists)


def test_list_cost_measures_a_query_with_no_network_connection(warmed_cost, no_hosted_endpoint):
    # Criterion 4: no paid call. With every network connection refused, the second query is measured from the cache
    # and the local model, and every list holds both queries.
    progress = []
    warmed_cost.cost.measure(WORKLOAD, warmed_cost.lists, warmed_cost.lists.queries[1], progress.append)
    assert {len(entries) for entries in warmed_cost.cost.lists.values()} == {2}
