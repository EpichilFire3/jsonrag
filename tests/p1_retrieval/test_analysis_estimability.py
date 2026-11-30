"""The card's own grid, where bm25-default runs only with the filter off and dense, hybrid and
bm25-ident under both filter levels: the analysis compares the retriever and the filter where all
their levels are estimable (the retriever over the filter-off rows, the filter over the retrievers
that run both filter levels), records the model column lme4 drops, does not stop, and computes each
pairwise and simple-effect contrast wherever that contrast is estimable, so within the filter on
hybrid and bm25-ident are estimated against dense and bm25-default is not
(.spec/p1-retrieval-build.md, requirement 14; card Addendum 1, item C; orchestrator rulings R14
and R19 d)."""

import math
import random
from pathlib import Path

import pytest
from build_once import build_once
from pairing import paired

from p1_retrieval.analysis import run_analysis

MODELS = [pytest.param("A", id="A"), pytest.param("B", id="B")]

# Every pair of the card's four retrievers, and the three pairs that both filter levels run.
ALL_RETRIEVER_PAIRS = {
    frozenset(("dense", "hybrid")),
    frozenset(("dense", "bm25-ident")),
    frozenset(("dense", "bm25-default")),
    frozenset(("hybrid", "bm25-ident")),
    frozenset(("hybrid", "bm25-default")),
    frozenset(("bm25-ident", "bm25-default")),
}
PAIRS_UNDER_BOTH_FILTER_LEVELS = {
    frozenset(("dense", "hybrid")),
    frozenset(("dense", "bm25-ident")),
    frozenset(("hybrid", "bm25-ident")),
}


@pytest.fixture(scope="module")
def card_grid_run(
    tmp_path_factory,
    describe_queries,
    drawn_rows,
    card_grid,
    table_version,
    write_per_query_table,
    read_analysis_outputs,
):
    """Table G: 4 w-guru documents with 30 operations x 4 queries = 16 queries on the card's grid of
    70 cells: 1,120 rows (model B: 896), hits drawn as drawn_rows draws them (0.95 under dense and
    hybrid, 0.60 under bm25-ident and bm25-default at the centre; no filter effect). No row has
    bm25-default with the filter on, so the retriever-by-filter column for that pair is zero in
    every row."""
    queries = [
        query
        for document in range(4)
        for query in describe_queries("guru", f"guru-doc-{document + 1}", 30, range(4 * document, 4 * document + 4))
    ]

    def build():
        directory = tmp_path_factory.mktemp("card-grid")
        write_per_query_table(
            directory, "per_query.tsv", drawn_rows(random.Random(2909), queries, table_version, card_grid)
        )
        run_analysis(directory)
        return str(directory)

    return read_analysis_outputs(Path(build_once(tmp_path_factory, "p1-card-grid-run", build)))


def finite_and_ordered(row):
    bounds = [float(row["lower"]), float(row["effect"]), float(row["upper"])]
    return ([math.isfinite(bound) for bound in bounds], sorted(bounds) == bounds)


@pytest.mark.parametrize("model", MODELS)
def test_retriever_effect_on_the_card_grid_is_estimated_over_the_filter_off_rows(model, card_grid_run):
    bm25_default = card_grid_run.level_row(model, "retriever", "bm25-default")
    assert -1.0 < float(bm25_default["lower"]) <= float(bm25_default["upper"]) < -0.03


@pytest.mark.parametrize("model", MODELS)
def test_filter_effect_on_the_card_grid_is_estimated(model, card_grid_run):
    (state,) = card_grid_run.factor_rows(model, "filter")
    assert finite_and_ordered(state) == ([True, True, True], True)


@pytest.mark.parametrize("model", MODELS)
def test_column_lme4_drops_on_the_card_grid_is_recorded(model, card_grid_run):
    assert "bm25-default" in card_grid_run.models[model]["dropped_columns"]


@pytest.mark.parametrize(("model", "level"), paired(MODELS, ["hybrid", "bm25-ident"]))
def test_within_the_filter_on_a_retriever_run_there_is_estimated_against_dense(model, level, card_grid_run):
    within_on = card_grid_run.simple_effects_within(model, "retriever", "filter", "on")
    assert (within_on[level]["reference"], finite_and_ordered(within_on[level])) == (
        "dense",
        ([True, True, True], True),
    )


@pytest.mark.parametrize("model", MODELS)
def test_within_the_filter_on_bm25_default_has_no_estimate_and_no_rows(model, card_grid_run):
    bm25_default = card_grid_run.simple_effects_within(model, "retriever", "filter", "on")["bm25-default"]
    assert (bm25_default["effect"], int(bm25_default["rows"])) == ("NA", 0)


@pytest.mark.parametrize("model", MODELS)
def test_the_cards_retriever_comparison_holds_every_pair_of_retrievers(model, card_grid_run):
    rows = card_grid_run.pair_rows(model, "retriever", support="common")
    assert {frozenset((row["level"], row["versus"])) for row in rows} == ALL_RETRIEVER_PAIRS


@pytest.mark.parametrize("model", MODELS)
def test_retriever_pairs_run_under_both_filter_levels_are_also_contrasted_wherever_estimable(model, card_grid_run):
    rows = card_grid_run.pair_rows(model, "retriever", support="pair")
    assert PAIRS_UNDER_BOTH_FILTER_LEVELS <= {frozenset((row["level"], row["versus"])) for row in rows}
