"""The screen's decision rule over graded screen rows (.epf3/spec/p3-agent-card.md, requirements 24 to 26).

The lead is the cell with the highest primary success pooled over DeepSeek and gpt-oss-20b, so a lead exists when the
two models rank different cells first; whole-spec and explicit-pointers are never lead or runner-up. Every other cell
is compared with the lead per model, paired by task over llm-style and human-persona tasks together, Holm-corrected
within one model; whole-spec on the tasks where it runs. A cell clearly worse on both models is eliminated; the best
survivor is the runner-up only when it is unresolved against the lead on either model. explicit-pointers is compared
with explicit per model on success and tokens and decides nothing.

Rows come from tests/p3_agent/agent_rows.py: 150 tasks, 3n/100 = 4.5 tasks. 10 losses are clearly worse, 4 unresolved,
1 equivalent. With every other contrast on a model at no difference, 7 losses have the exact sign-flip p 2 * 2^-7 =
0.015625, which Holm over the five contrasts against the lead makes 0.078125: unresolved, though clearly worse uncorrected.
"""

import pytest
from agent_rows import (
    CARD_TOOLS,
    EXPLICIT,
    IMPLICIT,
    LEAD,
    NO_RUNNER_UP_MISSES,
    POINTERS,
    RETRIEVER,
    SCREEN_MISSES,
    WHOLE_SPEC,
    build_screen_rows,
    first_human,
)

from p3_agent.decision import DEEPSEEK, GPT_OSS, decide_screen

WORSE = "clearly worse"
EQUIVALENT = "equivalent"
UNRESOLVED = "unresolved"

# DeepSeek ranks implicit first, gpt-oss-20b explicit; hybrid is first on neither but misses fewest pooled (4 of 300).
FIRST_ON_NEITHER = {
    LEAD: (2, 2),
    IMPLICIT: (0, 8),
    EXPLICIT: (8, 0),
    CARD_TOOLS: (12, 12),
    RETRIEVER: (12, 12),
    WHOLE_SPEC: (12, 12),
    POINTERS: (12, 12),
}
# DeepSeek ranks implicit first; explicit, first on gpt-oss-20b, misses fewest pooled (3 against hybrid's 6).
FIRST_ON_GPT_OSS_ONLY = {**FIRST_ON_NEITHER, LEAD: (2, 4), IMPLICIT: (0, 10), EXPLICIT: (3, 0)}

# card+tools 7 losses behind hybrid on DeepSeek, every other cell level with hybrid there and 10 losses behind on
# gpt-oss-20b, so hybrid leads and card+tools is the only DeepSeek contrast with a difference.
HOLM_MISSES = {
    LEAD: (2, 2),
    CARD_TOOLS: (9, 2),
    IMPLICIT: (2, 12),
    EXPLICIT: (2, 12),
    RETRIEVER: (2, 12),
    WHOLE_SPEC: (2, 12),
    POINTERS: (2, 12),
}

# implicit misses hybrid's two tasks and ten more, every one human-persona, on both models.
HUMAN_ONLY_LOSSES = frozenset(range(2)) | first_human(10, after=2)

LEADS = [
    pytest.param(FIRST_ON_NEITHER, LEAD, id="first-on-neither-model"),
    pytest.param(FIRST_ON_GPT_OSS_ONLY, EXPLICIT, id="first-on-gpt-oss-only"),
]

ELIMINATION = [
    pytest.param(IMPLICIT, True, id="clearly-worse-on-both"),
    pytest.param(RETRIEVER, False, id="clearly-worse-on-deepseek-only"),
    pytest.param(CARD_TOOLS, False, id="clearly-worse-on-gpt-oss-only"),
    pytest.param(EXPLICIT, False, id="unresolved"),
]

RUNNER_UP_UNRESOLVED = [
    pytest.param(SCREEN_MISSES, id="unresolved-on-deepseek"),
    pytest.param({**SCREEN_MISSES, EXPLICIT: (2, 6)}, id="unresolved-on-gpt-oss"),
]

# explicit-pointers 10 losses behind explicit on DeepSeek; level with explicit on gpt-oss-20b, where both are 10 losses
# behind hybrid, so a contrast taken against the lead instead of explicit reads clearly worse there.
POINTERS_AGAINST_EXPLICIT = {**SCREEN_MISSES, EXPLICIT: (6, 12), POINTERS: (16, 12)}

POINTERS_OUTCOMES = [
    pytest.param(DEEPSEEK, WORSE, id="ten-losses-behind-explicit-on-deepseek"),
    pytest.param(GPT_OSS, EQUIVALENT, id="level-with-explicit-on-gpt-oss"),
]


def find_contrast(screen, model, subject):
    """The screen's one contrast of subject against the lead on the model."""
    (contrast,) = [each for each in screen.contrasts if (each.model, each.subject) == (model, subject)]
    return contrast


def find_pointers(screen, model):
    """The screen's explicit-pointers contrast on the model."""
    (pointers,) = [each for each in screen.pointers if each.success.model == model]
    return pointers


@pytest.mark.parametrize(("misses", "lead"), LEADS)
def test_lead_is_the_cell_with_the_highest_pooled_primary_success(misses, lead):
    screen = decide_screen(build_screen_rows(misses))
    assert screen.lead == lead


@pytest.mark.parametrize(("cell", "is_eliminated"), ELIMINATION)
def test_cell_is_eliminated_only_when_clearly_worse_on_both_screen_models(cell, is_eliminated):
    screen = decide_screen(build_screen_rows(SCREEN_MISSES))
    assert (cell in screen.eliminated) is is_eliminated


@pytest.mark.parametrize("misses", RUNNER_UP_UNRESOLVED)
def test_best_survivor_unresolved_on_either_model_is_the_runner_up(misses):
    screen = decide_screen(build_screen_rows(misses))
    assert screen.runner_up == EXPLICIT


def test_best_survivor_equivalent_on_both_models_names_no_runner_up():
    screen = decide_screen(build_screen_rows(NO_RUNNER_UP_MISSES))
    assert screen.runner_up is None


def test_whole_spec_best_on_its_tasks_is_not_the_lead():
    screen = decide_screen(build_screen_rows({**SCREEN_MISSES, WHOLE_SPEC: (0, 0)}))
    assert screen.lead == LEAD


def test_whole_spec_best_on_its_tasks_is_not_the_runner_up():
    screen = decide_screen(build_screen_rows({**SCREEN_MISSES, WHOLE_SPEC: (0, 0)}))
    assert screen.runner_up == EXPLICIT


def test_whole_spec_is_compared_on_the_tasks_where_it_runs():
    screen = decide_screen(build_screen_rows(SCREEN_MISSES))
    assert find_contrast(screen, DEEPSEEK, WHOLE_SPEC).tasks == 100


def test_screen_contrast_pairs_llm_and_human_tasks_together():
    screen = decide_screen(build_screen_rows(SCREEN_MISSES))
    assert find_contrast(screen, GPT_OSS, IMPLICIT).tasks == 150


def test_losses_on_human_persona_tasks_alone_eliminate_a_cell():
    screen = decide_screen(build_screen_rows({**SCREEN_MISSES, IMPLICIT: (HUMAN_ONLY_LOSSES, HUMAN_ONLY_LOSSES)}))
    assert IMPLICIT in screen.eliminated


def test_screen_holm_family_is_the_five_contrasts_on_one_model():
    screen = decide_screen(build_screen_rows(HOLM_MISSES))
    assert find_contrast(screen, DEEPSEEK, CARD_TOOLS).p == pytest.approx(0.078125)


def test_seven_losses_alone_on_one_model_are_unresolved_after_holm():
    screen = decide_screen(build_screen_rows(HOLM_MISSES))
    assert find_contrast(screen, DEEPSEEK, CARD_TOOLS).outcome == UNRESOLVED


@pytest.mark.parametrize(("model", "outcome"), POINTERS_OUTCOMES)
def test_explicit_pointers_success_contrast_is_against_explicit_per_model(model, outcome):
    screen = decide_screen(build_screen_rows(POINTERS_AGAINST_EXPLICIT))
    assert find_pointers(screen, model).success.outcome == outcome


def test_explicit_pointers_contrast_reports_both_cells_tokens():
    # Every explicit-pointers row counts half an explicit row's prompt and output tokens.
    screen = decide_screen(build_screen_rows(SCREEN_MISSES, tokens={POINTERS: (5_000, 500)}))
    pointers = find_pointers(screen, DEEPSEEK)
    assert pointers.tokens_pointers / pointers.tokens_explicit == pytest.approx(0.5)


def test_explicit_pointers_best_everywhere_is_neither_lead_nor_runner_up():
    screen = decide_screen(build_screen_rows({**SCREEN_MISSES, POINTERS: (0, 0)}))
    assert (screen.lead, screen.runner_up) == (LEAD, EXPLICIT)
