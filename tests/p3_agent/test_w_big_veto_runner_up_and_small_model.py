"""The W-BIG veto on Gemma with the runner-up as its target, and the second configuration for small models, which the
veto never touches (.epf3/spec/p3-agent-card.md, Addendum 1 requirement 69, Addendum 2 requirement 72, requirements 30
and 31; ticket #107 criterion 6).

Rows come from tests/p3_agent/agent_rows.py: hybrid is the anchor, explicit the runner-up, 10 gains or losses on 100 tasks
are clearly better or worse, 2 losses are unresolved. The runner-up is 5 percent dearer by default, so on W-GURU, where it
is 2 losses behind on DeepSeek and Gemma (unresolved), the anchor is chosen.

- Gemma: the runner-up gains 10 on the anchor on W-BIG on Gemma alone, so the chosen anchor is clearly worse than the
  next-ranked eligible candidate on Gemma and the runner-up is chosen.
- Small models: the runner-up gains 10 on the anchor on W-GURU on gpt-oss-20b, so it is carried as the second
  configuration (requirement 31); it also loses 10 to the anchor on W-BIG on DeepSeek. Were the veto applied to it, the
  anchor would replace it; it is never vetoed, so it stays the runner-up.
"""

from agent_rows import COMPLETE, EXPLICIT, LEAD, build_run_rows, converge_of

from p3_agent.decision import DEEPSEEK, GEMMA, GPT_OSS, decide

GURU = "w-guru"
BIG = "w-big"
RUNNER = "runner-up"

UNRESOLVED_RUNNER_UP = {(DEEPSEEK, RUNNER, GURU): (2, 0), (GEMMA, RUNNER, GURU): (2, 0)}
ANCHOR_WORSE_ON_GEMMA_W_BIG = {**UNRESOLVED_RUNNER_UP, (GEMMA, RUNNER, BIG): (0, 10)}
SMALL_CARRIED_AND_WORSE_ON_W_BIG = {
    **UNRESOLVED_RUNNER_UP,
    (GPT_OSS, RUNNER, GURU): (0, 10),
    (DEEPSEEK, RUNNER, BIG): (10, 0),
}


def test_anchor_clearly_worse_than_the_runner_up_on_w_big_on_gemma_chooses_the_runner_up():
    decision = decide(build_run_rows(ANCHOR_WORSE_ON_GEMMA_W_BIG), COMPLETE)
    assert converge_of(decision).default == EXPLICIT


def test_veto_on_gemma_names_the_runner_up_as_its_target():
    decision = decide(build_run_rows(ANCHOR_WORSE_ON_GEMMA_W_BIG), COMPLETE)
    veto = converge_of(decision).veto
    assert (veto.is_triggered, veto.target) == (True, EXPLICIT)


def test_second_configuration_for_small_models_clearly_worse_on_w_big_is_never_vetoed():
    decision = decide(build_run_rows(SMALL_CARRIED_AND_WORSE_ON_W_BIG), COMPLETE)
    converge = converge_of(decision)
    assert (converge.default, converge.small) == (LEAD, EXPLICIT)
