"""Converge's ranking of the candidates, the minified outcome and the A/A floor (.epf3/spec/p3-agent-card.md,
requirements 28 to 30 and 32; ticket criteria 3 and 6).

The minified cell and the runner-up are each compared with the anchor per model on primary success on the 100 W-GURU
tasks, Holm-corrected within one model. A candidate clearly worse than the anchor on DeepSeek or Gemma is out; among the
rest a candidate clearly better on both DeepSeek and Gemma ranks first (several: the fewest tokens), otherwise
requirement 32 ranks them: tokens, differences under 2 percent tied, then LLM calls per task, then complexity; wall clock
decides nothing. The minified cell is chosen only when clearly better on both DeepSeek and Gemma, so the default
serialisation, unquoted, stands otherwise. The A/A repeat is the noise floor and never a candidate.

Rows come from tests/p3_agent/agent_rows.py: the screen leads with hybrid and carries explicit as the runner-up, or
carries none; on 100 W-GURU tasks 3n/100 is 3, so 10 gains or losses are clearly better or worse, 5 gains and 2 losses
unresolved, none equivalent. The anchor's rows count 11000 tokens, the minified cell's 10450 (5 percent fewer), the
runner-up's 11550 (5 percent more), 10780 (2 percent fewer), 10791 (1.9 percent fewer) or 9900 (10 percent fewer). The
A/A repeat on each model hits 4 of the anchor's 10 misses and misses 2 more of its W-GURU tasks: 6 flips over 100 tasks,
2 points up.
"""

import pytest
from agent_rows import (
    CHEAPER_1_9_PERCENT,
    CHEAPER_2_PERCENT,
    CHEAPER_10_PERCENT,
    COMPLETE,
    EXPLICIT,
    LEAD,
    build_run_rows,
    converge_of,
)

from p3_agent.decision import DEEPSEEK, GEMMA, GPT_OSS, decide

GURU = "w-guru"
RUNNER = "runner-up"
MINIFIED = "minified"
EQUIVALENT = "equivalent"

# The runner-up two losses behind the anchor on W-GURU on DeepSeek and Gemma: unresolved on both.
UNRESOLVED_RUNNER_UP = {(DEEPSEEK, RUNNER, GURU): (2, 0), (GEMMA, RUNNER, GURU): (2, 0)}
BETTER_ON_BOTH = {(DEEPSEEK, RUNNER, GURU): (0, 10), (GEMMA, RUNNER, GURU): (0, 10)}
MINIFIED_BETTER_ON_BOTH = {(DEEPSEEK, MINIFIED, GURU): (0, 10), (GEMMA, MINIFIED, GURU): (0, 10)}

# (effects, runner-up carried, the arms' own tokens, the default's serialisation).
MINIFIED_OUTCOMES = [
    pytest.param(
        {(DEEPSEEK, MINIFIED, GURU): (0, 5), (GEMMA, MINIFIED, GURU): (0, 5)},
        False,
        None,
        "unquoted",
        id="unresolved-and-5-percent-cheaper",
    ),
    pytest.param({(DEEPSEEK, MINIFIED, GURU): (0, 10)}, False, None, "unquoted", id="clearly-better-on-deepseek-only"),
    pytest.param({(GEMMA, MINIFIED, GURU): (0, 10)}, False, None, "unquoted", id="clearly-better-on-gemma-only"),
    pytest.param(MINIFIED_BETTER_ON_BOTH, False, None, "minified", id="clearly-better-on-both"),
    pytest.param(
        {**MINIFIED_BETTER_ON_BOTH, **BETTER_ON_BOTH},
        True,
        None,
        "minified",
        id="clearly-better-on-both-beside-a-dearer-clearly-better-runner-up",
    ),
]

# (effects, the arms' own tokens, LLM calls and seconds, the default). The minified cell is level with the anchor and 5
# percent cheaper in every case, so ranking it by tokens alone would choose it.
RANKING = [
    pytest.param(
        UNRESOLVED_RUNNER_UP,
        {RUNNER: CHEAPER_2_PERCENT},
        {RUNNER: 5},
        None,
        EXPLICIT,
        id="unresolved-runner-up-2-percent-cheaper",
    ),
    pytest.param(
        UNRESOLVED_RUNNER_UP,
        {RUNNER: CHEAPER_1_9_PERCENT},
        {RUNNER: 5},
        None,
        LEAD,
        id="under-2-percent-cheaper-ties-to-fewer-llm-calls",
    ),
    pytest.param(
        UNRESOLVED_RUNNER_UP,
        {RUNNER: CHEAPER_1_9_PERCENT},
        {RUNNER: 5},
        {"anchor": 600.0},
        LEAD,
        id="slower-anchor-still-ties-to-fewer-llm-calls",
    ),
    pytest.param(
        {(DEEPSEEK, RUNNER, GURU): (10, 0)},
        {RUNNER: CHEAPER_10_PERCENT},
        None,
        None,
        LEAD,
        id="cheaper-runner-up-clearly-worse-on-deepseek-is-out",
    ),
    pytest.param(
        {(GEMMA, RUNNER, GURU): (10, 0)},
        {RUNNER: CHEAPER_10_PERCENT},
        None,
        None,
        LEAD,
        id="cheaper-runner-up-clearly-worse-on-gemma-is-out",
    ),
    pytest.param(
        {**UNRESOLVED_RUNNER_UP, (GPT_OSS, RUNNER, GURU): (10, 0)},
        {RUNNER: CHEAPER_2_PERCENT},
        None,
        None,
        EXPLICIT,
        id="clearly-worse-on-gpt-oss-alone-stays",
    ),
    pytest.param(BETTER_ON_BOTH, None, None, None, EXPLICIT, id="dearer-runner-up-clearly-better-on-both-ranks-first"),
    pytest.param(
        {(DEEPSEEK, RUNNER, GURU): (0, 10)},
        None,
        None,
        None,
        LEAD,
        id="dearer-runner-up-clearly-better-on-deepseek-alone-does-not",
    ),
    pytest.param(
        {**MINIFIED_BETTER_ON_BOTH, **BETTER_ON_BOTH},
        {RUNNER: CHEAPER_10_PERCENT},
        None,
        None,
        EXPLICIT,
        id="several-clearly-better-go-to-the-fewest-tokens",
    ),
]


def find_floor(converge, model):
    """Converge's one A/A floor on the model."""
    (floor,) = [each for each in converge.floor if each.model == model]
    return floor


@pytest.mark.parametrize(("effects", "runner_up", "tokens", "serialisation"), MINIFIED_OUTCOMES)
def test_minified_cell_replaces_unquoted_only_when_clearly_better_on_deepseek_and_gemma(
    effects, runner_up, tokens, serialisation
):
    decision = decide(build_run_rows(effects, runner_up=runner_up, tokens=tokens), COMPLETE)
    assert converge_of(decision).serialisation == serialisation


@pytest.mark.parametrize(("effects", "tokens", "calls", "seconds", "default"), RANKING)
def test_converge_choice_follows_the_ranking_of_requirement_30(effects, tokens, calls, seconds, default):
    decision = decide(build_run_rows(effects, tokens=tokens, calls=calls, seconds=seconds), COMPLETE)
    assert converge_of(decision).default == default


def test_aa_repeat_rows_do_not_enter_the_minified_contrast():
    # The repeat hits every task the anchor's first run misses; the minified cell is level with the first run.
    decision = decide(build_run_rows(runner_up=False, repeat=(0, 10)), COMPLETE)
    converge = converge_of(decision)
    minified = [each for each in converge.contrasts if (each.model, each.subject) == (DEEPSEEK, converge.minified)]
    assert {each.outcome for each in minified} == {EQUIVALENT}


def test_aa_repeat_is_never_compared_with_the_anchor_as_a_candidate():
    decision = decide(build_run_rows(UNRESOLVED_RUNNER_UP, repeat=(0, 10)), COMPLETE)
    converge = converge_of(decision)
    assert converge.anchor not in {each.subject for each in converge.contrasts}


def test_aa_floor_counts_the_repeat_flips_on_its_tasks():
    decision = decide(build_run_rows(UNRESOLVED_RUNNER_UP), COMPLETE)
    floor = find_floor(converge_of(decision), DEEPSEEK)
    assert (floor.tasks, floor.flips) == (100, 6)


def test_aa_floor_delta_is_the_repeat_against_the_first_run():
    decision = decide(build_run_rows(UNRESOLVED_RUNNER_UP), COMPLETE)
    assert find_floor(converge_of(decision), GEMMA).delta == pytest.approx(2.0)
