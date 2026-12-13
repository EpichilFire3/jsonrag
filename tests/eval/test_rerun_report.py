"""Run 1's report and README decision (jsonrag_eval.rerun_report): the three-way split, the report's required parts, the
win rule and the README block.

Spec items (final-comparison-rerun): Behaviour 27 (every figure on all questions, run 0's 200 drawn and the never drawn),
28 (the pilot line pointing to the findings, the FHIR patients left out, the ODbL notice, the log of questions fixed or
dropped), 29 (run 1 wins when jsonrag tuned with tools beats standard tuned, by the script grade averaged over the two
models, on at least 3 of the 6 formats; the README chart then shows exactly those formats with three bars each, linked
to the report, and never mentions run 0), Failure 30 (a refused build is its own segment in the report).

Every row is written by hand (report_fixtures.slice_row, and report_fixtures.rows_with_wins for the win rule); every
expected rate is derived from the rows by hand.
"""

import pytest
from report_fixtures import (
    DEFAULT,
    MODEL_A,
    NOT_BUILT,
    TIES,
    TOOLS,
    TUNED,
    WINS,
    R,
    W,
    rows_with_wins,
    slice_row,
)

from jsonrag_eval.rerun_report import REFUSED, headline, is_win, readme_block, split_three, write_report
from jsonrag_eval.rerun_run import KeyFix
from jsonrag_eval.rerun_sweep import Check
from jsonrag_eval.slice_run import Draw

# The win rule (Behaviour 29).


@pytest.mark.parametrize(
    ("wins", "won"),
    [
        pytest.param(3, True, id="3-of-6"),
        pytest.param(2, False, id="2-of-6"),
    ],
)
def test_run_one_wins_with_3_formats_where_tools_beat_standard_tuned(wins, won):
    assert is_win(headline(rows_with_wins(wins))) is won


def test_headline_charts_exactly_the_formats_where_tools_beat_standard_tuned():
    assert set(headline(rows_with_wins(3)).formats) == set(WINS)


def test_headline_bars_are_the_script_grade_averaged_over_the_two_models():
    bars = {(bar.format, bar.arm): bar.rate for bar in headline(rows_with_wins(3)).bars}
    expected = {(fmt, arm): rate for fmt in WINS for arm, rate in ((TOOLS, 0.75), (TUNED, 0.25), (DEFAULT, 0.0))}
    assert bars == pytest.approx(expected)


REPORT = "docs/experiments/final-comparison-rerun/report.md"


def test_readme_block_links_to_the_report():
    assert REPORT in readme_block(headline(rows_with_wins(3)), REPORT, "headline.svg")


def test_readme_block_does_not_mention_run_zero():
    assert "run 0" not in readme_block(headline(rows_with_wins(3)), REPORT, "headline.svg").lower()


def test_readme_block_names_no_format_left_off_the_chart():
    block = readme_block(headline(rows_with_wins(3)), REPORT, "headline.svg")
    assert [fmt for fmt in TIES if fmt in block] == []


# The three-way split (Behaviour 27).


def test_three_way_split_gives_all_then_run_zero_drawn_then_never_drawn():
    rows = [slice_row("q-drawn", TOOLS, MODEL_A, R), slice_row("q-new", TOOLS, MODEL_A, W)]
    groups = [{row.question for row in group} for _, group in split_three(rows, {"q-drawn"})]
    assert groups == [{"q-drawn", "q-new"}, {"q-drawn"}, {"q-new"}]


# The report's required parts (Behaviour 28, Failure 30).

FINDINGS = "docs/findings/final-comparison-pilot.md"
LEFT_OUT = 4711


@pytest.fixture
def report():
    rows = [
        slice_row("q-drawn", TOOLS, MODEL_A, R),
        slice_row("q-drawn", TUNED, MODEL_A, W),
        slice_row("q-new", TOOLS, MODEL_A, W),
        slice_row("q-new", TUNED, MODEL_A, R),
        slice_row("fh-refused", TOOLS, MODEL_A, NOT_BUILT, fmt="fhir"),
        slice_row("fh-refused", TUNED, MODEL_A, W, fmt="fhir"),
    ]
    sample = Draw(
        seed=7,
        split="held_out",
        ids=("q-drawn", "q-new", "fh-refused"),
        short=(),
        run_zero=("q-drawn",),
        left_out=LEFT_OUT,
    )
    checks = (
        Check(name="check 1", figures=(), needed=2, passed=True),
        Check(name="check 2", figures=(), needed=3, passed=True),
    )
    fixes = (KeyFix(question="crd-items-kind", action="dropped", reason="its key points at items, not items.kind"),)
    return write_report(rows, sample, FINDINGS, checks, ((), ()), None, fixes, (), (None, ()))


def test_report_points_to_the_pilot_findings(report):
    assert FINDINGS in report


def test_report_says_the_jq_agent_works_in_a_terminal_setup_many_agents_lack(report):
    assert "terminal-style setup" in report


def test_report_states_how_many_fhir_patients_were_left_out(report):
    assert str(LEFT_OUT) in report


def test_report_carries_the_odbl_notice(report):
    assert "odbl" in report.lower()


def test_report_logs_the_questions_dropped_for_a_contradicting_key(report):
    assert "crd-items-kind" in report


def test_report_shows_a_refused_build_as_its_own_segment(report):
    assert REFUSED in report
