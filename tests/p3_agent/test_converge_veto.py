"""Converge's W-BIG veto and small-model configuration (.epf3/spec/p3-agent-card.md, requirements 30 and 31, Addendum 2
requirement 72; ticket criteria 4 and 5).

W-BIG veto: the target is the next-ranked eligible candidate, a candidate other than the chosen configuration and the
minified cell, under the W-GURU ranking. When the chosen configuration is clearly worse than it on the 100 W-BIG tasks,
on DeepSeek or Gemma, it is chosen. With no eligible candidate the chosen configuration stands and the veto is reported
as triggered with no eligible candidate.

Small-model configuration: when, on the 100 W-GURU tasks, the chosen configuration is clearly worse on gpt-oss-20b than
another candidate while not clearly worse than it on DeepSeek or Gemma, the candidate that ranks best on gpt-oss-20b is
carried as a second configuration.

Rows come from tests/p3_agent/agent_rows.py: hybrid is the anchor, explicit the runner-up when carried, 10 gains or
losses on 100 tasks are clearly better or worse, 4 losses (above the 3-task margin, sign-flip p 2^-3) and 2 losses are
unresolved. A runner-up 2 percent cheaper and unresolved is chosen on W-GURU; one 5 percent dearer is not.
"""

import pytest
from agent_rows import CHEAPER_2_PERCENT, COMPLETE, EXPLICIT, LEAD, build_run_rows, converge_of

from p3_agent.decision import DEEPSEEK, GEMMA, GPT_OSS, decide

GURU = "w-guru"
BIG = "w-big"
RUNNER = "runner-up"
MINIFIED = "minified"

UNRESOLVED_RUNNER_UP = {(DEEPSEEK, RUNNER, GURU): (2, 0), (GEMMA, RUNNER, GURU): (2, 0)}
CHEAPER_RUNNER_UP = {RUNNER: CHEAPER_2_PERCENT}

# The cheaper unresolved runner-up, chosen on W-GURU, 10 losses behind the anchor on W-BIG on Gemma (requirement 72's
# first example).
RUNNER_UP_WORSE_ON_GEMMA = {**UNRESOLVED_RUNNER_UP, (GEMMA, RUNNER, BIG): (10, 0)}
# No runner-up; the anchor, chosen, 10 losses behind the minified cell on W-BIG on DeepSeek (requirement 72's second).
ANCHOR_WORSE_THAN_MINIFIED = {(DEEPSEEK, MINIFIED, BIG): (0, 10)}

WORSE_ON_GPT_OSS_ALONE = {**UNRESOLVED_RUNNER_UP, (GPT_OSS, RUNNER, BIG): (10, 0)}
FOUR_LOSSES_ON_DEEPSEEK = {**UNRESOLVED_RUNNER_UP, (DEEPSEEK, RUNNER, BIG): (4, 0)}

NOT_TRIGGERED = [
    pytest.param(WORSE_ON_GPT_OSS_ALONE, id="clearly-worse-on-gpt-oss-alone"),
    pytest.param(FOUR_LOSSES_ON_DEEPSEEK, id="four-losses-on-deepseek-are-unresolved"),
]

# (effects, runner-up carried, the arms' own tokens, the default).
VETOES = [
    pytest.param(
        {**UNRESOLVED_RUNNER_UP, (DEEPSEEK, RUNNER, BIG): (0, 10)},
        True,
        None,
        EXPLICIT,
        id="anchor-clearly-worse-than-dearer-runner-up-on-deepseek",
    ),
    pytest.param(
        RUNNER_UP_WORSE_ON_GEMMA,
        True,
        CHEAPER_RUNNER_UP,
        LEAD,
        id="cheaper-runner-up-clearly-worse-on-gemma",
    ),
    pytest.param(WORSE_ON_GPT_OSS_ALONE, True, CHEAPER_RUNNER_UP, EXPLICIT, id="clearly-worse-on-gpt-oss-alone"),
    pytest.param(
        FOUR_LOSSES_ON_DEEPSEEK,
        True,
        CHEAPER_RUNNER_UP,
        EXPLICIT,
        id="four-losses-on-deepseek-are-unresolved",
    ),
    pytest.param(
        {**UNRESOLVED_RUNNER_UP, (DEEPSEEK, MINIFIED, BIG): (0, 10)},
        True,
        CHEAPER_RUNNER_UP,
        EXPLICIT,
        id="minified-is-never-the-target",
    ),
    pytest.param(ANCHOR_WORSE_THAN_MINIFIED, False, None, LEAD, id="anchor-clearly-worse-than-minified-no-runner-up"),
]

# (effects, the arms' own tokens, the small-model configuration).
SMALL_MODEL = [
    pytest.param(
        {**UNRESOLVED_RUNNER_UP, (GPT_OSS, RUNNER, GURU): (10, 0)},
        CHEAPER_RUNNER_UP,
        LEAD,
        id="chosen-runner-up-clearly-worse-on-gpt-oss",
    ),
    pytest.param(
        {**UNRESOLVED_RUNNER_UP, (GPT_OSS, RUNNER, GURU): (0, 10)},
        None,
        EXPLICIT,
        id="anchor-clearly-worse-on-gpt-oss-than-dearer-runner-up",
    ),
    pytest.param(
        {(DEEPSEEK, RUNNER, GURU): (0, 10), (GPT_OSS, RUNNER, GURU): (0, 10)},
        None,
        None,
        id="also-clearly-worse-on-deepseek",
    ),
    pytest.param(
        {(GEMMA, RUNNER, GURU): (0, 10), (GPT_OSS, RUNNER, GURU): (0, 10)},
        None,
        None,
        id="also-clearly-worse-on-gemma",
    ),
    pytest.param(UNRESOLVED_RUNNER_UP, CHEAPER_RUNNER_UP, None, id="no-difference-on-gpt-oss"),
]


@pytest.mark.parametrize(("effects", "runner_up", "tokens", "default"), VETOES)
def test_w_big_veto_chooses_the_next_ranked_eligible_candidate(effects, runner_up, tokens, default):
    decision = decide(build_run_rows(effects, runner_up=runner_up, tokens=tokens), COMPLETE)
    assert converge_of(decision).default == default


def test_veto_with_no_eligible_candidate_is_triggered_with_no_target():
    decision = decide(build_run_rows(ANCHOR_WORSE_THAN_MINIFIED, runner_up=False), COMPLETE)
    veto = converge_of(decision).veto
    assert (veto.is_triggered, veto.target) == (True, None)


def test_veto_that_moves_the_choice_names_its_target():
    decision = decide(build_run_rows(RUNNER_UP_WORSE_ON_GEMMA, tokens=CHEAPER_RUNNER_UP), COMPLETE)
    veto = converge_of(decision).veto
    assert (veto.is_triggered, veto.target) == (True, LEAD)


@pytest.mark.parametrize("effects", NOT_TRIGGERED)
def test_veto_is_not_triggered_without_a_clearly_worse_w_big_contrast(effects):
    decision = decide(build_run_rows(effects, tokens=CHEAPER_RUNNER_UP), COMPLETE)
    assert converge_of(decision).veto.is_triggered is False


@pytest.mark.parametrize(("effects", "tokens", "small"), SMALL_MODEL)
def test_small_model_configuration_follows_requirement_31(effects, tokens, small):
    decision = decide(build_run_rows(effects, tokens=tokens), COMPLETE)
    assert converge_of(decision).small == small
