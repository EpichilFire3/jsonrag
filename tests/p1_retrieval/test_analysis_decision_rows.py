"""Which rows models A and B are fitted on (.spec/p1-retrieval-build.md, requirement 14; card
Addendum 1, items C and D): the decision query set only, the W-GURU queries in their own scope under
bge-small-en-v1.5 whose document has more than 10 operations; and for model B only the operation and
operation+component cells."""

import random

import pytest

from p1_retrieval.analysis import run_analysis

# Under xdist every worker rebuilds a module's R fits; one group keeps the tests that share the
# session's regular_run (and this module's own runs) on one worker, which pays for them once (#78).
pytestmark = pytest.mark.xdist_group("p1-regular-run")


@pytest.fixture(scope="module")
def exclusion_run(
    tmp_path_factory, describe_queries, drawn_rows, table_version, write_per_query_table, read_analysis_outputs
):
    """Table X. Decision rows: 16 queries x 40 cells = 640 (model B: 16 x 32 = 512), on a W-GURU
    document with 11 operations (8 queries) and one with 30 (8 queries, 5 of them under the model's
    hub name BAAI/bge-small-en-v1.5). Rows that must not enter, each sized so a leak shows by its
    surplus in model A: decision query 9 again under text-embedding-3-large (40), queries 10 and 11
    again in a pooled condition (80), 3 W-REST queries on a 40-operation document (120), 4 W-GURU
    queries on a document with exactly 10 operations (160). Dropping the hub-named rows would show
    as 200 short, dropping the 11-operation document as 320 short."""
    queries = [
        *describe_queries("guru", "guru-doc-11-ops", 11, range(1, 9)),
        *describe_queries("guru", "guru-doc-30-ops", 30, range(9, 12)),
        *describe_queries("guru", "guru-doc-30-ops", 30, range(12, 17), embedding_model="BAAI/bge-small-en-v1.5"),
        *describe_queries("guru", "guru-doc-30-ops", 30, range(9, 10), embedding_model="text-embedding-3-large"),
        *describe_queries("guru", "guru-doc-30-ops", 30, range(10, 12), condition="pooled-30"),
        *describe_queries("rest", "rest-doc-40-ops", 40, range(1, 4), workload="w-rest"),
        *describe_queries("guru", "guru-doc-10-ops", 10, range(17, 21)),
    ]
    directory = tmp_path_factory.mktemp("exclusions")
    write_per_query_table(directory, "per_query.tsv", drawn_rows(random.Random(2907), queries, table_version))
    run_analysis(directory)
    return read_analysis_outputs(directory)


@pytest.mark.parametrize(("model", "rows"), [pytest.param("A", 640, id="A"), pytest.param("B", 512, id="B")])
def test_models_are_fitted_on_the_decision_rows_only(model, rows, exclusion_run):
    assert int(exclusion_run.models[model]["rows"]) == rows


@pytest.mark.parametrize("model", [pytest.param("A", id="A"), pytest.param("B", id="B")])
def test_models_count_the_decision_queries_only(model, exclusion_run):
    assert int(exclusion_run.models[model]["queries"]) == 16


def test_model_b_is_fitted_on_operation_and_operation_component_rows_only(regular_run):
    assert int(regular_run.models["B"]["rows"]) == 3840
