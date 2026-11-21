"""The card's four-step fit procedure (.spec/p1-retrieval-build.md, requirement 14; card Addendum 1,
item C): (1) glmer with bobyqa; (2) on any convergence or singularity warning, allFit across the
available optimizers, accepted when the fixed effects agree within 0.01 on the log-odds scale;
(3) otherwise the same without the document random effect; (4) otherwise the paired bootstrap over
queries, 10,000 resamples under a recorded seed, giving each factor's contrast and claiming no
interaction. The output names the step reached; steps 1 to 3 add simple effects."""

import random
import re
from pathlib import Path

import pytest
from build_once import build_once

from p1_retrieval.analysis import run_analysis


MODELS = [pytest.param("A", id="A"), pytest.param("B", id="B")]
BOOTSTRAP_SEED = 31
STEP_4_QUERY = "guru-q000"

# How analysis_models.tsv records step 2's refits, one per available optimizer (5): "<k> of 5 refits
# returned[ (<optimizer> error: <message>; ...)]; fixed-effect spread <x> on the log-odds scale over the
# <k> that returned; accepted" or "...; not accepted".
REFITS = re.compile(
    r"(?P<returned>\d+) of 5 refits returned(?: \(.*\))?; fixed-effect spread (?P<spread>\S+) on the log-odds "
    r"scale over the (?P=returned) that returned; (?P<verdict>accepted|not accepted)"
)
# Step 3 accepted: its first fit without the document effect was clean, or its refits were accepted.
STEP_3_ACCEPTED = re.compile(r"first fit: (?:clean|.+; accepted)")
OUTCOME_SEPARATOR = "; "
SPREAD = 0.01


@pytest.fixture(scope="module")
def singular_run(tmp_path_factory, singular_rows, write_per_query_table, read_analysis_outputs):

    def build():
        directory = tmp_path_factory.mktemp("singular")
        write_per_query_table(directory, "per_query.tsv", singular_rows)
        run_analysis(directory)
        return str(directory)

    return read_analysis_outputs(Path(build_once(tmp_path_factory, "p1-singular-run", build)))


@pytest.fixture(scope="module")
def single_document_run(
    tmp_path_factory, describe_queries, drawn_rows, table_version, write_per_query_table, read_analysis_outputs
):
    """Table D1: 24 decision queries on one W-GURU document with 30 operations, 40 cells each: 960
    rows (model B: 768), hits drawn as drawn_rows draws them. With one document, no fit with a
    document random effect exists at steps 1 and 2; without it, 24 queries with differing hit
    rates leave a query random effect to fit at step 3."""
    queries = describe_queries("guru", "guru-doc-1", 30, range(1, 25))

    def build():
        directory = tmp_path_factory.mktemp("single-document")
        write_per_query_table(directory, "per_query.tsv", drawn_rows(random.Random(2908), queries, table_version))
        run_analysis(directory)
        return str(directory)

    return read_analysis_outputs(Path(build_once(tmp_path_factory, "p1-single-document-run", build)))


@pytest.fixture(scope="module")
def bootstrap_run(tmp_path_factory, bootstrap_rows, write_per_query_table, read_analysis_outputs):
    """Table B1: table B's first query alone, 40 rows on one W-GURU document with 30 operations. No
    glmer call can fit it: the document effect has one level at steps 1 and 2, the query effect has
    one level at step 3, and style and author have one level throughout. Only step 4 remains, and
    with one query every resample is that query: dense hits in half its cells, over all rows and over
    the filter-off rows, and bm25-default in none, so the retriever contrast of bm25-default against
    dense is -0.5 in either model."""

    def build():
        directory = tmp_path_factory.mktemp("bootstrap")
        one_query = [row for row in bootstrap_rows if row["query_id"] == STEP_4_QUERY]
        write_per_query_table(directory, "per_query.tsv", one_query)
        run_analysis(directory, seed=BOOTSTRAP_SEED)
        return str(directory)

    return read_analysis_outputs(Path(build_once(tmp_path_factory, "p1-bootstrap-run", build)))


@pytest.fixture(scope="module")
def repeated_step_4_outputs(tmp_path_factory, bootstrap_rows, write_per_query_table, read_analysis_outputs):
    """Table B2: table B's first 8 queries, all on one w-guru document with 30 operations, 320 rows,
    every query written as llm style by Claude. No glmer call can fit it: the document effect has one
    level at steps 1 and 2, and style and author, which models A and B take as covariates, have one
    level at step 3. Step 4 resamples 8 queries whose contrasts differ for every factor but the
    retriever, so its intervals depend on which queries each resample draws. Run twice in one
    directory with one seed; each run's outputs read as bytes, and the first run read back."""
    rows = [
        {**row, "style": "llm", "author": "Claude"}
        for row in bootstrap_rows
        if row["document"] == "guru-doc-1"
    ]

    def build():
        directory = tmp_path_factory.mktemp("repeated-step-4")
        write_per_query_table(directory, "per_query.tsv", rows)
        run_analysis(directory, seed=BOOTSTRAP_SEED)
        first = {path.name: path.read_bytes() for path in directory.glob("analysis_*")}
        run_analysis(directory, seed=BOOTSTRAP_SEED)
        second = {path.name: path.read_bytes() for path in directory.glob("analysis_*")}
        return str(directory), first, second

    directory, first, second = build_once(tmp_path_factory, "p1-repeated-step-4", build)
    return read_analysis_outputs(Path(directory)), first, second


@pytest.mark.parametrize("model", MODELS)
def test_singular_first_fit_is_accepted_at_step_2_when_the_optimizers_agree(model, singular_run):
    assert singular_run.models[model]["fit_step"] == "2"


def test_claims_from_a_refitted_model_name_the_step_reached(singular_run):
    assert {(row["model"], row["fit_step"]) for row in singular_run.effects} == {("A", "2"), ("B", "2")}


@pytest.mark.parametrize("model", MODELS)
def test_model_accepted_before_step_4_reports_its_interactions_fitted(model, singular_run):
    assert singular_run.models[model]["interaction"] == "fitted"


@pytest.mark.parametrize("model", MODELS)
def test_table_without_a_fit_at_steps_1_and_2_is_accepted_at_step_3(model, single_document_run):
    assert single_document_run.models[model]["fit_step"] == "3"


@pytest.mark.parametrize("model", MODELS)
def test_table_that_fits_only_at_step_4_is_reported_at_step_4(model, bootstrap_run):
    assert bootstrap_run.models[model]["fit_step"] == "4"


@pytest.mark.parametrize("model", MODELS)
def test_step_4_claims_no_interaction(model, bootstrap_run):
    assert bootstrap_run.models[model]["interaction"] == "not claimed"


def test_step_4_writes_no_simple_effects(bootstrap_run):
    assert bootstrap_run.simple_effects == []


@pytest.mark.parametrize("model", MODELS)
def test_step_4_gives_the_paired_bootstrap_contrast_of_the_retriever(model, bootstrap_run):
    (retriever,) = bootstrap_run.factor_rows(model, "retriever")
    estimate = (float(retriever["effect"]), float(retriever["lower"]), float(retriever["upper"]))
    assert estimate == pytest.approx((-0.5, -0.5, -0.5), abs=1e-6)


@pytest.mark.parametrize(
    ("model", "claims"),
    [
        pytest.param(
            "A",
            {("partition", "4"), ("breadcrumb", "4"), ("retriever", "4"), ("filter", "4")},
            id="A",
        ),
        pytest.param(
            "B",
            {("partition", "4"), ("embedded_text", "4"), ("breadcrumb", "4"), ("retriever", "4"), ("filter", "4")},
            id="B",
        ),
    ],
)
def test_step_4_gives_a_contrast_for_every_factor_of_the_model(model, claims, bootstrap_run):
    assert {(row["factor"], row["fit_step"]) for row in bootstrap_run.model_rows(model)} == claims


def test_step_4_records_the_seed_it_was_given(bootstrap_run):
    assert int(float(bootstrap_run.run["seed"])) == BOOTSTRAP_SEED


@pytest.mark.parametrize("model", MODELS)
def test_singular_first_fit_records_its_singularity_at_step_1(model, singular_run):
    assert "singular fit" in singular_run.models[model]["step_1"].split(OUTCOME_SEPARATOR)


@pytest.mark.parametrize("model", MODELS)
def test_step_2_records_its_refits_accepted_within_the_spread(model, singular_run):
    refits = REFITS.fullmatch(singular_run.models[model]["step_2"])
    assert (refits["verdict"], float(refits["spread"]) <= SPREAD) == ("accepted", True)


@pytest.mark.parametrize("model", MODELS)
def test_steps_after_an_accepted_step_2_are_recorded_as_not_run(model, singular_run):
    outcomes = singular_run.models[model]
    assert (outcomes["step_3"], outcomes["step_4"]) == ("not run", "not reached")


@pytest.mark.parametrize("model", MODELS)
def test_unfittable_first_fit_records_its_error_at_step_1(model, single_document_run):
    assert single_document_run.models[model]["step_1"].startswith("error: ")


@pytest.mark.parametrize("model", MODELS)
def test_step_3_records_its_accepted_fit_without_the_document_effect(model, single_document_run):
    step_3 = single_document_run.models[model]["step_3"]
    assert STEP_3_ACCEPTED.fullmatch(step_3) is not None, step_3


@pytest.mark.parametrize("model", MODELS)
def test_step_4_is_recorded_as_not_reached_after_a_fit_at_step_3(model, single_document_run):
    assert single_document_run.models[model]["step_4"] == "not reached"


@pytest.mark.parametrize("model", MODELS)
def test_step_4_table_records_the_errors_of_steps_1_and_3(model, bootstrap_run):
    outcomes = bootstrap_run.models[model]
    starts = (outcomes["step_1"].startswith("error: "), outcomes["step_3"].startswith("first fit: error: "))
    assert starts == (True, True)


@pytest.mark.parametrize("model", MODELS)
def test_step_4_records_the_bootstrap_as_reached(model, bootstrap_run):
    assert bootstrap_run.models[model]["step_4"] == "reached"


@pytest.mark.parametrize("model", MODELS)
def test_table_of_several_queries_that_fits_only_at_step_4_is_reported_at_step_4(model, repeated_step_4_outputs):
    first_outputs, _, _ = repeated_step_4_outputs
    assert first_outputs.models[model]["fit_step"] == "4"


def test_two_runs_of_a_step_4_table_with_one_seed_write_identical_outputs(repeated_step_4_outputs):
    _, first, second = repeated_step_4_outputs
    assert first == second
