"""Effects on the recall scale over a table with one large factor and one without effect: each
level's average marginal effect against the control cell's level with a 95 percent interval, a level
inert when its interval lies within the 3-point margin, a factor inert when every pair of its levels
is, simple effects beside them, and every claim naming the fit step behind it
(.spec/p1-retrieval-build.md, requirement 14; card Addendum 1, item C, models A and B; orchestrator
ruling R14: reference levels, pairwise inertness, simple effects)."""

import pytest

# Under xdist every worker rebuilds a module's R fits; one group keeps the tests that share the
# session's regular_run (and this module's own runs) on one worker, which pays for them once (#78).
pytestmark = pytest.mark.xdist_group("p1-regular-run")

FIT_STEPS = {"1", "2", "3", "4"}


def test_large_effect_level_has_an_interval_outside_the_margin(regular_run):
    # Table R's retriever: hit probability 0.60 under bm25-default against 0.95 under dense, the
    # reference, at the random effects' centre: an effect of -0.35 on the recall scale.
    (retriever,) = regular_run.factor_rows("A", "retriever")
    assert -1.0 < float(retriever["lower"]) <= float(retriever["upper"]) < -0.03


def test_large_effect_factor_is_not_reported_inert(regular_run):
    levels = {row["inert"] for row in regular_run.factor_rows("A", "retriever")}
    pairs = {row["inert"] for row in regular_run.pair_rows("A", "retriever", support="common")}
    assert (levels, pairs) == ({"FALSE"}, {"FALSE"})


def test_factor_without_effect_is_reported_inert(regular_run):
    levels = {row["inert"] for row in regular_run.factor_rows("A", "filter")}
    pairs = {row["inert"] for row in regular_run.pair_rows("A", "filter", support="common")}
    assert (levels, pairs) == ({"TRUE"}, {"TRUE"})


def test_factor_inertness_is_decided_over_every_pair_of_its_levels(regular_run):
    rows = regular_run.pair_rows("A", "partition", support="common")
    pairs = {frozenset((row["level"], row["versus"])) for row in rows}
    assert pairs == {
        frozenset(("recursive-json", "operation")),
        frozenset(("recursive-json", "operation+component")),
        frozenset(("operation", "operation+component")),
    }


def test_every_factor_claim_names_the_fit_step_of_its_model(regular_run):
    claimed = {(row["model"], row["fit_step"]) for row in regular_run.effects}
    fitted = {(model, row["fit_step"]) for model, row in regular_run.models.items()}
    assert claimed == fitted
    assert {model: step in FIT_STEPS for model, step in fitted} == {"A": True, "B": True}


@pytest.mark.parametrize(
    ("model", "factors"),
    [
        pytest.param("A", {"partition", "breadcrumb", "retriever", "filter"}, id="A-without-embedded-text"),
        pytest.param("B", {"partition", "embedded_text", "breadcrumb", "retriever", "filter"}, id="B"),
    ],
)
def test_model_reports_effects_for_the_factors_the_card_names(model, factors, regular_run):
    assert {row["factor"] for row in regular_run.model_rows(model)} == factors


@pytest.mark.parametrize(
    ("model", "references"),
    [
        pytest.param(
            "A",
            {("partition", "recursive-json"), ("breadcrumb", "none"), ("retriever", "dense"), ("filter", "off")},
            id="A",
        ),
        pytest.param(
            "B",
            {
                ("partition", "operation"),
                ("embedded_text", "full"),
                ("breadcrumb", "none"),
                ("retriever", "dense"),
                ("filter", "off"),
            },
            id="B",
        ),
    ],
)
def test_levels_are_compared_against_the_control_cells_levels(model, references, regular_run):
    assert {(row["factor"], row["reference"]) for row in regular_run.model_rows(model)} == references


@pytest.mark.parametrize(
    ("model", "factors"),
    [
        pytest.param("A", {"partition", "breadcrumb", "retriever", "filter"}, id="A"),
        pytest.param("B", {"partition", "embedded_text", "breadcrumb", "retriever", "filter"}, id="B"),
    ],
)
def test_a_fitted_model_writes_simple_effects_within_its_other_factors(model, factors, regular_run):
    rows = regular_run.simple_effect_rows(model)
    named = {(row["factor"] in factors, row["within"] in factors - {row["factor"]}, row["at"] != "") for row in rows}
    assert named == {(True, True, True)}
