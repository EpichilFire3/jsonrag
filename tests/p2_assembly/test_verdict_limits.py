"""What the verdict cannot claim and what stage 2a measured (.spec/p2-assembly-card.md, Behaviour 29 and 30, Addendum
requirements 27, 55, 56, 58, 59, 67 and 69, Addendum 6's sixth-cell names; ticket criteria 3 and 4).

Whenever a cheaper unresolved cell wins, the verdict states that a loss smaller than the run can detect has not been
ruled out. It records Groq's precision as undisclosed and leaves the choice to the user's Gate 2. It reports how many
operations deref-control failed on (library failures, apart from renders over the node cap), stage 2a's ceiling from
the estimator's record, the x- share per workload, inlined coverage weighted by field count, the reachability share
judged on minified with renders that have no text counted apart, the sixth cell's name from the plan and from stage
2a's rows, and why no convergence cell ran when the sixth serialisation failed round-trip under its policy. When the
default budget is 4k, it says 4k's accuracy is untested (an implementer ruling on requirement 27, tested as the code's
documented contract).

Inputs come from tests/p2_assembly/verdict_stub.py through render_case. Pointers + minified (270 tokens) wins over the
anchor (400): with nine request losses on DeepSeek (at 3n/100 = 9) or six factual losses (at 3n/100 = 6) it is
unresolved there and still the default. Stage 2a's tables hold 17 deref-control library failures beside 4 deref-control
renders over the node cap, a ceiling of 73 minutes, x- shares of 0.1370 (W-BIG) and 0.2180 (W-GURU), budgeted-1k +
minified coverage of 0.6420 on W-GURU, a W-GURU budgeted-1k reachability share of 0.8125 and 13 deref-control renders
with no text, which the "## Stage 2a" section's reachability table gives as the last cell of its W-GURU deref-control
row. With the sixth (yaml) clearly better on request validity on DeepSeek and Gemma the winners are pointers +
minified and inline-stub + yaml; their combination, pointers + yaml, fails round-trip in stage 2a's rows, so it does not
run. Ten request losses of budgeted-1k + minified on DeepSeek make the default budget 4k.

The limits section states the spec's Out of scope items, each found by a distinctive phrase within a span of another,
not by its wording: the carried LLMs and phase 0's findings not re-tested; accuracy above 6,000 tokens or on W-BIG; the
accuracy of the 4k and 16k budgets; TSCG and frontier models; retrieval and agent loops; accuracy inside a real result
list, an upper bound; a list-level token budget; comparing Sonnet 5 with gpt-oss-20b from phase 0's rows; the paper's
result-assembly section (no breadcrumb, per-result budgets); then each pinned endpoint's precision, Groq's undisclosed.

Shares are matched as a fraction or a percentage.
"""

import re

import pytest
from decision_stub import (
    BUDGETED,
    FACTUAL_ACCURACY,
    POINTERS,
    REQUEST_VALIDITY,
    SIXTH_BETTER,
    SIXTH_FAILS_UNDER_POINTERS,
)
from gate_stub import DEEPSEEK
from verdict_stub import flatten_text, is_near, match_count, read_section, read_table_cells

UNDETECTABLE_LOSS = r"loss smaller than .{0,80}detect.{0,80}not (?:been |yet )?ruled out"
CHEAPER_UNRESOLVED = "A cheaper unresolved cell"
LIMITS = "Limits"
STAGE_2A = "Stage 2a"

OUT_OF_SCOPE = [
    pytest.param("phase 0", r"re-?tested", id="carried-llms-and-phase-0-findings-not-re-tested"),
    pytest.param(r"6,?000|\b6k\b", "W-BIG", id="accuracy-above-6000-tokens-or-on-w-big"),
    pytest.param(r"\b4k\b", r"\b16k\b", id="accuracy-of-the-4k-and-16k-budgets"),
    pytest.param("TSCG", "frontier", id="tscg-and-frontier-models"),
    pytest.param("retrieval", r"agent loops?", id="retrieval-and-agent-loops"),
    pytest.param("result list", "upper bound", id="accuracy-inside-a-real-result-list-an-upper-bound"),
    pytest.param("list-level", "budget", id="list-level-token-budget"),
    pytest.param("breadcrumb", "per-result", id="paper-result-assembly-section"),
]

CHEAPER_UNRESOLVED_WINNER = [
    pytest.param({(DEEPSEEK, REQUEST_VALIDITY, POINTERS): (9, 0)}, id="nine-request-losses-on-deepseek"),
    pytest.param({(DEEPSEEK, FACTUAL_ACCURACY, POINTERS): (6, 0)}, id="six-factual-losses-on-deepseek"),
]

EXTENSION_SHARES = [
    pytest.param(r"0\.137|13\.7", id="w-big"),
    pytest.param(r"0\.218|21\.8", id="w-guru"),
]


@pytest.mark.parametrize("effects", CHEAPER_UNRESOLVED_WINNER)
def test_cheaper_unresolved_winner_carries_the_undetectable_loss(effects, render_case):
    verdict = render_case(effects)
    section = read_section(verdict, CHEAPER_UNRESOLVED)
    assert re.search(UNDETECTABLE_LOSS, flatten_text(section), re.IGNORECASE) is not None


def test_verdict_records_groq_precision_as_undisclosed(render_case):
    verdict = render_case()
    assert is_near(read_section(verdict, LIMITS), "Groq", "undisclosed", 120)


@pytest.mark.parametrize(("first", "second"), OUT_OF_SCOPE)
def test_limits_state_each_out_of_scope_item(first, second, render_case):
    verdict = render_case()
    assert is_near(read_section(verdict, LIMITS), first, second, 300)


def test_limits_state_sonnet_5_is_not_compared_with_gpt_oss_20b(render_case):
    verdict = render_case()
    assert is_near(read_section(verdict, LIMITS), "Sonnet 5", "gpt-oss-20b", 200)


def test_verdict_leaves_the_choice_to_gate_2(render_case):
    verdict = render_case()
    assert "gate 2" in flatten_text(verdict).lower()


def test_verdict_counts_deref_control_library_failures(render_case):
    verdict = render_case()
    assert is_near(verdict, "library", match_count(17), 160)


def test_verdict_reports_the_measured_stage_2a_ceiling(render_case):
    verdict = render_case()
    assert is_near(verdict, "ceiling", match_count(73), 160)


@pytest.mark.parametrize("share", EXTENSION_SHARES)
def test_verdict_reports_each_workload_extension_share(share, render_case):
    verdict = render_case()
    assert re.search(share, flatten_text(verdict)) is not None


def test_verdict_reports_weighted_coverage(render_case):
    verdict = render_case()
    assert re.search(r"0\.642|64\.2", flatten_text(verdict)) is not None


def test_verdict_reports_the_minified_reachability_share(render_case):
    verdict = render_case()
    assert re.search(r"0\.812|81\.2", flatten_text(verdict)) is not None


def test_verdict_counts_reachability_renders_with_no_text(render_case):
    verdict = render_case()
    rows = read_table_cells(read_section(verdict, STAGE_2A))
    assert "13" in [cells[-1] for cells in rows if {"w-guru", "deref-control"} <= set(cells)]


def test_verdict_names_the_sixth_cell_from_plan_and_rows(render_case):
    verdict = render_case()
    assert is_near(verdict, "sixth", r"\byaml\b", 120)


def test_verdict_says_why_no_convergence_cell_ran(render_case):
    verdict = render_case(SIXTH_BETTER, changes=SIXTH_FAILS_UNDER_POINTERS)
    assert is_near(verdict, "convergence", r"round.?trip", 200)


def test_4k_budget_is_reported_untested(render_case):
    verdict = render_case({(DEEPSEEK, REQUEST_VALIDITY, BUDGETED): (10, 0)})
    # The limits section always names the 4k budget's accuracy; the default budget's note is what is asserted.
    outside_limits = verdict.replace(read_section(verdict, LIMITS), "")
    assert is_near(outside_limits, r"\b4k\b", "untested", 200)
