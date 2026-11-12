"""Step 2's decision over the refits (ticket criterion 2; card Addendum 1, item C (2); orchestrator
ruling R19 c and g): the refits are accepted only when at least two returned and the largest range of
any one fixed effect across those that returned is within 0.01 on the log-odds scale; an errored
refit is named and left out of the spread; fewer than two returned is not accepted and has no spread.
No table drives the analysis into a rejected step 2 under lme4 as installed, so the decision is
tested where the analysis takes it, judge_refits in analysis.R, over crafted estimates, through
Rscript. analysis.R only defines its functions when sourced. Every spread keeps a margin either side
of 0.01, because the comparison is in floating point. The outcome is the step-2 text the analysis
writes to analysis_models.tsv."""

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
    "judged <- judge_refits({arguments}); "
    'cat(judged$accepted, judged$spread, judged$outcome, sep = "\\t")'
)


def judge_refits(arguments):
    """judge_refits(<arguments>) run in R: its accepted, spread and outcome, as R prints them."""
    judged = subprocess.run(
        [shutil.which("Rscript"), "-e", JUDGE.format(arguments=arguments), str(ANALYSIS_R)],
        capture_output=True,
        text=True,
        check=True,
    )
    return tuple(judged.stdout.split("\t"))


@pytest.mark.parametrize(
    ("arguments", "accepted", "spread", "outcome"),
    [
        pytest.param(
            "c(bobyqa = 1.000, Nelder_Mead = 1.004, nlminbwrap = NA)",
            "TRUE",
            0.004,
            "2 of 3 refits returned (nlminbwrap error); fixed-effect spread 0.004 on the log-odds scale "
            "over the 2 that returned; accepted",
            id="two-of-three-returned-within-0.01",
        ),
        pytest.param(
            "list(bobyqa = c(1.000, -0.500), Nelder_Mead = c(1.003, -0.506))",
            "TRUE",
            0.006,
            "2 of 2 refits returned; fixed-effect spread 0.006 on the log-odds scale over the 2 that returned; "
            "accepted",
            id="largest-range-of-two-effects-within-0.01",
        ),
        pytest.param(
            "c(bobyqa = 1.000, Nelder_Mead = 1.015, nlminbwrap = 1.005)",
            "FALSE",
            0.015,
            "3 of 3 refits returned; fixed-effect spread 0.015 on the log-odds scale over the 3 that returned; "
            "not accepted",
            id="three-returned-over-0.01",
        ),
        pytest.param(
            "list(bobyqa = c(1.000, -0.500), Nelder_Mead = c(1.002, -0.515))",
            "FALSE",
            0.015,
            "2 of 2 refits returned; fixed-effect spread 0.015 on the log-odds scale over the 2 that returned; "
            "not accepted",
            id="second-effect-over-0.01-while-the-first-is-within",
        ),
    ],
)
def test_step_2_judges_the_refits_that_returned_by_their_spread(arguments, accepted, spread, outcome):
    judged_accepted, judged_spread, judged_outcome = judge_refits(arguments)
    assert (judged_accepted, float(judged_spread), judged_outcome) == (
        accepted,
        pytest.approx(spread, abs=1e-9),
        outcome,
    )


@pytest.mark.parametrize(
    ("arguments", "outcome"),
    [
        pytest.param(
            'list(bobyqa = c(1.0, -0.5), Nelder_Mead = NULL, nlminbwrap = NA), '
            'c(Nelder_Mead = "error: failed to converge")',
            "1 of 3 refits returned (Nelder_Mead error: failed to converge; nlminbwrap error); "
            "fewer than two returned, so no spread; not accepted",
            id="one-returned",
        ),
        pytest.param(
            "list(bobyqa = NULL, Nelder_Mead = NA)",
            "0 of 2 refits returned (bobyqa error; Nelder_Mead error); fewer than two returned, so no spread; "
            "not accepted",
            id="none-returned",
        ),
    ],
)
def test_step_2_does_not_accept_fewer_than_two_returned_refits(arguments, outcome):
    assert judge_refits(arguments) == ("FALSE", "NA", outcome)
