"""The verdict's evidence on each pre-registered hypothesis (.spec/p2-assembly-card.md, Behaviour 30a, Addendum 1
requirements 44 and 48, Addendum 8 requirement 77; ticket criterion 5).

Each hypothesis is judged by the contrast it names, with no test beyond the decision rule's own, and is reported as
unresolved when the data cannot separate the cells:
- Stripe: a stage 2a measurement on pretty, reported as true or false, read from stage 2a's per-document p95 rows
  (Inputs.documents): true when stripe_spec3.json's deref-control p95 is above 16,000, false at or below, with
  inline-stub's p95 beside it and library failures counted apart; unresolved when there are no per-document rows or
  Stripe lacks a row under either policy. GitHub's deref-control p95 (41,250) is above 16,000 in every case, so a
  verdict that read another document than Stripe's shows it.
- Minified and the best other format (the plan's sixth, yaml): supported when each saves tokens against pretty at p95
  and neither is clearly worse on DeepSeek or Gemma. Minified being clearly worse than pretty is read as pretty being
  clearly better than the anchor (an implementer ruling, tested as the code's documented contract).
- Unquoted and gpt-oss-20b: supported when inline-stub + unquoted is clearly worse on gpt-oss-20b and on neither
  DeepSeek nor Gemma.
- Pointers on factual tasks: supported when pointers + minified is clearly worse on the factual tasks at reference depth
  1 or more, on both DeepSeek and Gemma; unresolved when on one.
- Budgeted-1k and depth: supported when budgeted-1k + minified is clearly worse on the factual tasks at depth 2 or more
  and not clearly worse at depth 0, on both DeepSeek and Gemma; unresolved when on one.
The depth-restricted contrasts use the clearly worse thresholds within that depth's tasks (a net loss of more than
3n/100 tasks and a sign-flip p below 0.05), are not Holm-corrected and are reported as exploratory.

Inputs come from tests/p2_assembly/verdict_stub.py through render_case. A cell's factual losses start at index 40, at
depth 4 (folded into "2 or more"). At depth 1 or more (108 tasks) 3n/100 is 3.24 and at 2 or more (67 tasks) 2.01: six
losses there have p = 2^-5 = 0.03125 and are clearly worse, five have p = 2^-4 = 0.0625 and are not. Over all 200
factual tasks six losses are not above 3n/100 = 6, so the depth restriction is what makes them clearly worse. 73
budgeted-1k losses reach indices 107 to 112, six tasks at depth 0 (92 tasks, 3n/100 = 2.76). Over the six-cell family,
ten request losses (Holm p 0.0098) and eight factual losses (Holm p 0.039) are clearly worse, nine request losses (at
3n/100 = 9) are not, and ten request gains are clearly better (the decision rule's own tests).

On a run that is not complete (stopped at the spend cap, or paused), hypotheses 2 to 5 are unresolved, saying the run
is not complete; ALL_SUPPORTED makes each of them supported on a complete run, so the incomplete run is what makes them
unresolved. Hypothesis 1 is stage 2a's measurement and is still judged.

A judgement is read from the "## Pre-registered hypotheses" section's items that name the hypothesis: stripe; pretty,
without stripe; unquoted; pointers; budgeted-1k.
"""

import pytest
from decision_stub import BUDGETED, FACTUAL_ACCURACY, POINTERS, PRETTY, REQUEST_VALIDITY, SIXTH, UNQUOTED
from gate_stub import DEEPSEEK, GEMMA, GPT_OSS
from verdict_stub import (
    HYPOTHESES,
    STRIPE,
    build_documents,
    build_verdict_plan,
    find_judgements,
    flatten_text,
    has_number,
    is_near,
    join_hypothesis_items,
    match_count,
    read_section,
)

SUPPORTED = "supported"
UNRESOLVED = "unresolved"
TRUE = "true"
FALSE = "false"
STRIPE_WORDS = (TRUE, FALSE, UNRESOLVED)

STRIPE_CASES = [
    pytest.param(build_documents(16001), TRUE, id="deref-control-p95-above-16000"),
    pytest.param(build_documents(16000), FALSE, id="deref-control-p95-at-16000"),
    pytest.param(build_documents(15999), FALSE, id="deref-control-p95-below-16000-github-above"),
    pytest.param(None, UNRESOLVED, id="no-per-document-rows"),
    pytest.param([], UNRESOLVED, id="empty-per-document-rows"),
    pytest.param(
        build_documents(16001, leave_out={(STRIPE, "deref-control")}), UNRESOLVED, id="no-deref-control-row-on-stripe"
    ),
    pytest.param(
        build_documents(16001, leave_out={(STRIPE, "inline-stub")}), UNRESOLVED, id="no-inline-stub-row-on-stripe"
    ),
    pytest.param(
        build_documents(16001, leave_out={(STRIPE, "deref-control"), (STRIPE, "inline-stub")}),
        UNRESOLVED,
        id="github-rows-alone",
    ),
]

# Each of hypotheses 2 to 5 supported on a complete run: neither yaml nor minified clearly worse; inline-stub +
# unquoted clearly worse on gpt-oss-20b alone; pointers + minified and budgeted-1k + minified six factual losses at
# depth 4 on DeepSeek and Gemma.
ALL_SUPPORTED = {
    (GPT_OSS, REQUEST_VALIDITY, UNQUOTED): (10, 0),
    (DEEPSEEK, FACTUAL_ACCURACY, POINTERS): (6, 0),
    (GEMMA, FACTUAL_ACCURACY, POINTERS): (6, 0),
    (DEEPSEEK, FACTUAL_ACCURACY, BUDGETED): (6, 0),
    (GEMMA, FACTUAL_ACCURACY, BUDGETED): (6, 0),
}
# (include, exclude) naming each of hypotheses 2 to 5.
LATER_HYPOTHESES = [
    pytest.param(r"\bpretty\b", "stripe", id="minified-and-the-best-other-format"),
    pytest.param(r"\bunquoted\b", None, id="unquoted-and-gpt-oss-20b"),
    pytest.param(r"\bpointers\b", None, id="pointers-on-factual-tasks"),
    pytest.param(r"budgeted-1k", None, id="budgeted-1k-and-depth"),
]
UNFINISHED = [
    pytest.param("stopped", "logged cost reached the USD 3.00 spend cap", id="stopped-at-the-spend-cap"),
    pytest.param("paused", "gpt-oss-20b used its 8 attempts", id="paused"),
]
# Every candidate under inline-stub costs more than pretty (900); yaml stays the cheapest candidate under every policy.
SIXTH_COSTLY_TOKENS = {
    "inline-stub": {"pretty": 900, "minified": 400, "unquoted": 420, "ts-like": 960, "yaml": 950, "flat-paths": 970},
    "pointers": {"pretty": 610, "minified": 270, "unquoted": 280, "ts-like": 301, "yaml": 275, "flat-paths": 433},
    "budgeted-1k": {"pretty": 990, "minified": 812, "unquoted": 830, "ts-like": 845, "yaml": 820, "flat-paths": 950},
}

FORMATS = [
    pytest.param({}, SUPPORTED, id="both-save-tokens-and-neither-is-clearly-worse"),
    pytest.param({(DEEPSEEK, REQUEST_VALIDITY, SIXTH): (10, 0)}, UNRESOLVED, id="sixth-clearly-worse-on-deepseek"),
    pytest.param({(GEMMA, FACTUAL_ACCURACY, SIXTH): (8, 0)}, UNRESOLVED, id="sixth-clearly-worse-on-gemma"),
    pytest.param(
        {(GEMMA, REQUEST_VALIDITY, PRETTY): (0, 10)}, UNRESOLVED, id="pretty-clearly-better-than-minified-on-gemma"
    ),
    pytest.param(
        {(DEEPSEEK, FACTUAL_ACCURACY, PRETTY): (0, 8)}, UNRESOLVED, id="pretty-clearly-better-than-minified-on-deepseek"
    ),
    pytest.param({(GPT_OSS, REQUEST_VALIDITY, SIXTH): (10, 0)}, SUPPORTED, id="sixth-clearly-worse-on-gpt-oss-alone"),
    pytest.param({(DEEPSEEK, REQUEST_VALIDITY, SIXTH): (9, 0)}, SUPPORTED, id="nine-sixth-losses-at-3n-over-100"),
]

UNQUOTED_ON_GPT_OSS = [
    pytest.param({(GPT_OSS, REQUEST_VALIDITY, UNQUOTED): (10, 0)}, SUPPORTED, id="request-validity-on-gpt-oss-alone"),
    pytest.param({(GPT_OSS, FACTUAL_ACCURACY, UNQUOTED): (8, 0)}, SUPPORTED, id="factual-accuracy-on-gpt-oss-alone"),
    pytest.param(
        {(GPT_OSS, REQUEST_VALIDITY, UNQUOTED): (10, 0), (DEEPSEEK, REQUEST_VALIDITY, UNQUOTED): (10, 0)},
        UNRESOLVED,
        id="also-clearly-worse-on-deepseek",
    ),
    pytest.param(
        {(GPT_OSS, REQUEST_VALIDITY, UNQUOTED): (10, 0), (GEMMA, FACTUAL_ACCURACY, UNQUOTED): (8, 0)},
        UNRESOLVED,
        id="also-clearly-worse-on-gemma",
    ),
    pytest.param(
        {(GPT_OSS, REQUEST_VALIDITY, UNQUOTED): (9, 0)}, UNRESOLVED, id="nine-losses-on-gpt-oss-at-3n-over-100"
    ),
    pytest.param({}, UNRESOLVED, id="clearly-worse-nowhere"),
]

POINTERS_AT_DEPTH = [
    pytest.param(
        {(DEEPSEEK, FACTUAL_ACCURACY, POINTERS): (6, 0), (GEMMA, FACTUAL_ACCURACY, POINTERS): (6, 0)},
        SUPPORTED,
        id="six-losses-at-depth-1-or-more-on-deepseek-and-gemma",
    ),
    pytest.param({(DEEPSEEK, FACTUAL_ACCURACY, POINTERS): (6, 0)}, UNRESOLVED, id="clearly-worse-on-deepseek-alone"),
    pytest.param({(GEMMA, FACTUAL_ACCURACY, POINTERS): (6, 0)}, UNRESOLVED, id="clearly-worse-on-gemma-alone"),
    pytest.param(
        {(DEEPSEEK, FACTUAL_ACCURACY, POINTERS): (5, 0), (GEMMA, FACTUAL_ACCURACY, POINTERS): (5, 0)},
        UNRESOLVED,
        id="five-losses-p-above-0-05",
    ),
    pytest.param({(GPT_OSS, FACTUAL_ACCURACY, POINTERS): (6, 0)}, UNRESOLVED, id="clearly-worse-on-gpt-oss-alone"),
    pytest.param({}, UNRESOLVED, id="no-difference"),
]

BUDGETED_AT_DEPTH = [
    pytest.param(
        {(DEEPSEEK, FACTUAL_ACCURACY, BUDGETED): (6, 0), (GEMMA, FACTUAL_ACCURACY, BUDGETED): (6, 0)},
        SUPPORTED,
        id="six-losses-at-depth-2-or-more-none-at-depth-0",
    ),
    pytest.param(
        {(DEEPSEEK, FACTUAL_ACCURACY, BUDGETED): (73, 0), (GEMMA, FACTUAL_ACCURACY, BUDGETED): (73, 0)},
        UNRESOLVED,
        id="also-clearly-worse-at-depth-0",
    ),
    pytest.param({(DEEPSEEK, FACTUAL_ACCURACY, BUDGETED): (6, 0)}, UNRESOLVED, id="clearly-worse-on-deepseek-alone"),
    pytest.param(
        {(DEEPSEEK, FACTUAL_ACCURACY, BUDGETED): (5, 0), (GEMMA, FACTUAL_ACCURACY, BUDGETED): (5, 0)},
        UNRESOLVED,
        id="five-losses-p-above-0-05",
    ),
    pytest.param({}, UNRESOLVED, id="no-difference"),
]


@pytest.mark.parametrize(("documents", "judgement"), STRIPE_CASES)
def test_stripe_hypothesis_follows_stripes_deref_control_p95(documents, judgement, render_case):
    verdict = render_case(documents=documents)
    assert find_judgements(verdict, "stripe", words=STRIPE_WORDS) == {judgement}


def test_stripe_hypothesis_reports_stripes_deref_control_p95(render_case):
    verdict = render_case(documents=build_documents(16001))
    assert has_number(join_hypothesis_items(verdict, "stripe"), 16001, 0.5)


def test_stripe_hypothesis_reports_inline_stubs_p95_beside_it(render_case):
    verdict = render_case(documents=build_documents(16001))
    assert has_number(join_hypothesis_items(verdict, "stripe"), 9137, 0.5)


def test_stripe_hypothesis_counts_library_failures_apart(render_case):
    verdict = render_case(documents=build_documents(16001))
    assert is_near(join_hypothesis_items(verdict, "stripe"), "librar", match_count(7), 160)


@pytest.mark.parametrize(("state", "reason"), UNFINISHED)
def test_stripe_hypothesis_is_still_judged_on_a_run_that_is_not_complete(state, reason, render_case):
    verdict = render_case(documents=build_documents(16001), state=state, reason=reason)
    assert find_judgements(verdict, "stripe", words=STRIPE_WORDS) == {TRUE}


@pytest.mark.parametrize(("include", "exclude"), LATER_HYPOTHESES)
def test_later_hypotheses_are_supported_on_the_complete_run(include, exclude, render_case):
    verdict = render_case(ALL_SUPPORTED)
    assert find_judgements(verdict, include, exclude=exclude) == {SUPPORTED}


@pytest.mark.parametrize(("state", "reason"), UNFINISHED)
@pytest.mark.parametrize(("include", "exclude"), LATER_HYPOTHESES)
def test_later_hypotheses_are_unresolved_on_a_run_that_is_not_complete(include, exclude, state, reason, render_case):
    verdict = render_case(ALL_SUPPORTED, state=state, reason=reason)
    assert find_judgements(verdict, include, exclude=exclude) == {UNRESOLVED}


@pytest.mark.parametrize(("state", "reason"), UNFINISHED)
def test_hypotheses_say_the_run_is_not_complete(state, reason, render_case):
    verdict = render_case(ALL_SUPPORTED, state=state, reason=reason)
    assert "the run is not complete" in flatten_text(read_section(verdict, HYPOTHESES)).lower()


@pytest.mark.parametrize(("effects", "judgement"), FORMATS)
def test_formats_hypothesis_follows_the_contrasts(effects, judgement, render_case):
    verdict = render_case(effects)
    assert find_judgements(verdict, r"\bpretty\b", exclude="stripe") == {judgement}


def test_formats_hypothesis_is_unresolved_when_the_sixth_saves_nothing(render_case):
    verdict = render_case(plan=build_verdict_plan(SIXTH_COSTLY_TOKENS), tokens=SIXTH_COSTLY_TOKENS)
    assert find_judgements(verdict, r"\bpretty\b", exclude="stripe") == {UNRESOLVED}


@pytest.mark.parametrize(("effects", "judgement"), UNQUOTED_ON_GPT_OSS)
def test_unquoted_hypothesis_follows_gpt_oss_alone_being_worse(effects, judgement, render_case):
    verdict = render_case(effects)
    assert find_judgements(verdict, r"\bunquoted\b") == {judgement}


@pytest.mark.parametrize(("effects", "judgement"), POINTERS_AT_DEPTH)
def test_pointers_hypothesis_reads_depth_1_or_more(effects, judgement, render_case):
    verdict = render_case(effects)
    assert find_judgements(verdict, r"\bpointers\b") == {judgement}


@pytest.mark.parametrize(("effects", "judgement"), BUDGETED_AT_DEPTH)
def test_budgeted_hypothesis_reads_depth_2_up_against_0(effects, judgement, render_case):
    verdict = render_case(effects)
    assert find_judgements(verdict, r"budgeted-1k") == {judgement}


def test_depth_restricted_contrasts_are_reported_exploratory(render_case):
    verdict = render_case()
    assert "exploratory" in flatten_text(verdict).lower()


def test_verdict_says_ts_like_differs_from_maninger(render_case):
    verdict = render_case()
    assert is_near(verdict, "ts-like", "Maninger", 200)
