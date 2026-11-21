"""Step 2's decision over the refits (ticket criterion 2; card Addendum 1, item C (2); orchestrator
ruling R19 c and g): the refits are accepted only when at least two returned and the largest range of
any one fixed effect across those that returned is within 0.01 on the log-odds scale; a failed refit
is named with its outcome and left out of the spread; fewer than two returned is not accepted and has
no spread. No table drives the analysis into a rejected step 2 under lme4 as installed, so the
decision is tested where the analysis takes it, judge_refits in analysis.R, through Rscript, over
crafted refits in the shape the analysis passes: fixed-effect vectors named by term, one per
optimizer, NULL for a refit that failed, and every optimizer's outcome. analysis.R only defines its
functions when sourced. The spreads sit 0.0005 either side of 0.01 at the closest, clear of the
floating-point edge. The outcome is the step-2 text the analysis writes to analysis_models.tsv."""

import shutil
import subprocess
from pathlib import Path

import pytest

from p1_retrieval import analysis

ANALYSIS_R = Path(analysis.__file__).with_name("analysis.R")

# R code: source analysis.R (named by the first trailing argument), judge the refits, print the
# verdict, the spread and the outcome text, tab-separated.
JUDGE = (
    "source(commandArgs(trailingOnly = TRUE)[1]); "
    "judged <- judge_refits({estimates}, {outcomes}); "
    'cat(judged$accepted, judged$spread, judged$outcome, sep = "\\t")'
)


def judge_refits(estimates, outcomes):
    """judge_refits(<estimates>, <outcomes>) run in R: its accepted, spread and outcome, as R prints them."""
    judged = subprocess.run(
        [shutil.which("Rscript"), "-e", JUDGE.format(estimates=estimates, outcomes=outcomes), str(ANALYSIS_R)],
        capture_output=True,
        text=True,
        check=True,
    )
    return tuple(judged.stdout.split("\t"))


@pytest.mark.parametrize(
    ("estimates", "outcomes", "accepted", "spread", "outcome"),
    [
        pytest.param(
            "list(bobyqa = c(a = 1.000, b = -0.500), Nelder_Mead = c(a = 1.004, b = -0.501), nlminbwrap = NULL)",
            'c(bobyqa = "clean", Nelder_Mead = "clean", nlminbwrap = "error: failed to converge")',
            "TRUE",
            0.004,
            "2 of 3 refits returned (nlminbwrap error: failed to converge); fixed-effect spread 0.004 on the "
            "log-odds scale over the 2 that returned; accepted",
            id="two-of-three-returned-within-0.01",
        ),
        pytest.param(
            "list(bobyqa = c(a = 1.000, b = -0.500), Nelder_Mead = c(a = 1.003, b = -0.506))",
            'c(bobyqa = "clean", Nelder_Mead = "clean")',
            "TRUE",
            0.006,
            "2 of 2 refits returned; fixed-effect spread 0.006 on the log-odds scale over the 2 that returned; "
            "accepted",
            id="largest-range-of-two-effects-within-0.01",
        ),
        pytest.param(
            "list(bobyqa = c(a = 0.0000, b = -0.5000), Nelder_Mead = c(a = 0.0095, b = -0.5020))",
            'c(bobyqa = "clean", Nelder_Mead = "clean")',
            "TRUE",
            0.0095,
            "2 of 2 refits returned; fixed-effect spread 0.0095 on the log-odds scale over the 2 that returned; "
            "accepted",
            id="spread-0.0095-just-within-0.01",
        ),
        pytest.param(
            "list(bobyqa = c(a = 0.0000, b = -0.5000), Nelder_Mead = c(a = 0.0105, b = -0.5020))",
            'c(bobyqa = "clean", Nelder_Mead = "clean")',
            "FALSE",
            0.0105,
            "2 of 2 refits returned; fixed-effect spread 0.0105 on the log-odds scale over the 2 that returned; "
            "not accepted",
            id="spread-0.0105-just-over-0.01",
        ),
        pytest.param(
            "list(bobyqa = c(a = 1.000, b = -0.500), Nelder_Mead = c(a = 1.015, b = -0.501), "
            "nlminbwrap = c(a = 1.005, b = -0.502))",
            'c(bobyqa = "clean", Nelder_Mead = "clean", nlminbwrap = "clean")',
            "FALSE",
            0.015,
            "3 of 3 refits returned; fixed-effect spread 0.015 on the log-odds scale over the 3 that returned; "
            "not accepted",
            id="three-returned-over-0.01",
        ),
        pytest.param(
            "list(bobyqa = c(a = 1.000, b = -0.500), Nelder_Mead = c(a = 1.002, b = -0.515))",
            'c(bobyqa = "clean", Nelder_Mead = "clean")',
            "FALSE",
            0.015,
            "2 of 2 refits returned; fixed-effect spread 0.015 on the log-odds scale over the 2 that returned; "
            "not accepted",
            id="second-effect-over-0.01-while-the-first-is-within",
        ),
    ],
)
def test_step_2_judges_the_refits_that_returned_by_their_spread(estimates, outcomes, accepted, spread, outcome):
    judged_accepted, judged_spread, judged_outcome = judge_refits(estimates, outcomes)
    assert (judged_accepted, float(judged_spread), judged_outcome) == (
        accepted,
        pytest.approx(spread, abs=1e-9),
        outcome,
    )


@pytest.mark.parametrize(
    ("estimates", "outcomes", "outcome"),
    [
        pytest.param(
            "list(bobyqa = c(a = 1.0, b = -0.5), Nelder_Mead = NULL, nlminbwrap = NULL)",
            'c(bobyqa = "clean", Nelder_Mead = "error: failed to converge", '
            'nlminbwrap = "error: maximum number of function evaluations exceeded")',
            "1 of 3 refits returned (Nelder_Mead error: failed to converge; nlminbwrap error: maximum number of "
            "function evaluations exceeded); fewer than two returned, so no spread; not accepted",
            id="one-returned",
        ),
        pytest.param(
            "list(bobyqa = NULL, Nelder_Mead = NULL)",
            'c(bobyqa = "error: failed to converge", Nelder_Mead = "error: failed to converge")',
            "0 of 2 refits returned (bobyqa error: failed to converge; Nelder_Mead error: failed to converge); "
            "fewer than two returned, so no spread; not accepted",
            id="none-returned",
        ),
    ],
)
def test_step_2_does_not_accept_fewer_than_two_returned_refits(estimates, outcomes, outcome):
    assert judge_refits(estimates, outcomes) == ("FALSE", "NA", outcome)
