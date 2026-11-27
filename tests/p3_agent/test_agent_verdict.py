"""The P3-agent verdict's content (.epf3/spec/p3-agent-card.md, requirements 43 and 45, Addendum 2 requirement 72,
Addendum 4 requirement 74; ticket criterion 9).

The verdict reports, in P2's shape, the decision table per model and contrast, the A/A floor, results per workload and
per query style, the providers served and spend against the balance, each pre-registered hypothesis, the veto when it
triggered with no eligible candidate, that P3 has no W-REST confirmation, and that Gate 2 decides.

The run's rows come from tests/p3_agent/agent_rows.py: a screen in which implicit is clearly worse than hybrid on both
models, and converge rows in which the cheaper unresolved runner-up is chosen. 4100 rows at USD 0.0005 each log USD
2.05; the status gives a balance of USD 9.13 before the run and 7.08 after. Each model's rows are served by a provider of
its own: Parasail for DeepSeek, Nebius for Gemma, Cerebras for gpt-oss-20b.

A table is read as P2's verdict tests read one: a markdown row is a line starting with "|", cells stripped and
lower-cased, separator rows left out. A number is read as P2's are: a number inside a name (gpt-oss-20b) is not one.
"""

import re

import pytest
from agent_rows import (
    CHEAPER_2_PERCENT,
    IMPLICIT,
    VERDICT_STATUS,
    build_run_rows,
)

from p3_agent.decision import DEEPSEEK, GEMMA
from p3_agent.verdict import CONTRAST_HEADER, render_verdict

RUNNER_UP_CHOSEN = {(DEEPSEEK, "runner-up", "w-guru"): (2, 0), (GEMMA, "runner-up", "w-guru"): (2, 0)}
# No runner-up carried; the anchor, chosen, clearly worse than the minified cell on W-BIG on DeepSeek.
ANCHOR_WORSE_THAN_MINIFIED = {(DEEPSEEK, "minified", "w-big"): (0, 10)}

PROVIDERS = [
    pytest.param("Parasail", id="deepseek-provider"),
    pytest.param("Nebius", id="gemma-provider"),
    pytest.param("Cerebras", id="gpt-oss-provider"),
]


@pytest.fixture(scope="module")
def verdict():
    """The verdict of the complete run whose cheaper unresolved runner-up is chosen."""
    rows = build_run_rows(RUNNER_UP_CHOSEN, tokens={"runner-up": CHEAPER_2_PERCENT})
    return render_verdict(rows, VERDICT_STATUS)


def read_numbers(text):
    """The numbers in text, as floats; a number that is part of a name is not one, and a number written with thousands
    separators is one number."""
    found = re.findall(r"(?<![\w.,])-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\w|\.\d|,\d)", text)
    return [float(number.replace(",", "")) for number in found]


def has_number(text, value, tolerance):
    """Whether text holds a number within tolerance of value."""
    return any(abs(number - value) <= tolerance for number in read_numbers(text))


def read_tables(text):
    """Each markdown table in text as (header cells, row cells), stripped and lower-cased, separator rows left out."""
    tables = []
    current = []
    for line in [*text.splitlines(), ""]:
        if line.strip().startswith("|"):
            current.append([cell.strip().lower() for cell in line.strip().strip("|").split("|")])
        elif current:
            tables.append(current)
            current = []
    return [
        (rows[0], [row for row in rows[1:] if not all(re.fullmatch(r":?-+:?", cell) for cell in row)])
        for rows in tables
    ]


def read_contrast_rows(text):
    """The rows of every table in text headed by the contrast header, each as a mapping from column to cell."""
    header = [name.lower() for name in CONTRAST_HEADER]
    return [dict(zip(header, row, strict=False)) for columns, rows in read_tables(text) if columns == header for row in rows]


@pytest.mark.parametrize("provider", PROVIDERS)
def test_verdict_names_every_provider_served(provider, verdict):
    assert provider in verdict


def test_verdict_reports_the_balance_before_the_run(verdict):
    assert has_number(verdict, 9.13, 0.006)


def test_verdict_reports_the_logged_spend(verdict):
    assert has_number(verdict, 2.05, 0.006)


def test_verdict_says_gate_2_decides(verdict):
    assert re.search(r"Gate 2", verdict) is not None


def test_verdict_contrast_table_holds_the_eliminated_cells_outcome(verdict):
    rows = read_contrast_rows(verdict)
    assert any(IMPLICIT in row["contrast"] and row["outcome"] == "clearly worse" for row in rows)


def test_verdict_shows_the_aa_floor(verdict):
    assert re.search(r"A/A", verdict) is not None


def test_verdict_reports_results_per_workload(verdict):
    assert {name for name in ("w-guru", "w-big") if name in verdict.lower()} == {"w-guru", "w-big"}


def test_verdict_reports_results_per_query_style(verdict):
    assert {name for name in ("llm", "human") if name in verdict.lower()} == {"llm", "human"}


def test_verdict_states_there_is_no_w_rest_confirmation(verdict):
    assert "w-rest" in verdict.lower()


def test_verdict_has_a_pre_registered_hypotheses_section(verdict):
    assert re.search(r"hypothes", verdict, re.IGNORECASE) is not None


def test_verdict_reports_the_veto_triggered_with_no_eligible_candidate():
    rows = build_run_rows(ANCHOR_WORSE_THAN_MINIFIED, runner_up=False)
    assert re.search(r"no eligible candidate", render_verdict(rows, VERDICT_STATUS), re.IGNORECASE) is not None
