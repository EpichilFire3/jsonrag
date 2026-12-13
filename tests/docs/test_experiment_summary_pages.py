"""Each experiment with a committed record has one summary page outside the experiment directories,
docs/experiments/<name>.md.

The pages are free to choose their words. What is read is the word for each part (question, design, result, product) or,
for the change, the heading "What it changed", in any case; a figure after the first mention of the result, written as a
decimal, a percentage or a count out of a total; and a relative link that leads into the experiment's record. Whether a
figure is the record's own is not read."""

import re
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[2]
PAGES = REPOSITORY / "docs" / "experiments"
LINK_TARGET = re.compile(r"\](?:\(|:\s*)<?([^)\s>#]+)")
PARTS = {
    "question": r"\bquestions?\b",
    "design": r"\bdesign",
    "result with its numbers": r"\bresults?\b.*?(?:\d\.\d|\d ?%|\d percent\b|\d (?:of|out of|/) (?:the )?\d)",
    "what it changed in the product": r"\bwhat it changed\b|\bproduct\b",
}

each_experiment = pytest.mark.parametrize(
    ("page", "record"),
    [
        pytest.param("p0-embed-screen.md", "phase_0/P0-embed-screen", id="P0-embed-screen"),
        pytest.param("p0-llm-frontier.md", "phase_0/P0-llm-frontier", id="P0-llm-frontier"),
        pytest.param("p0-llm-screen.md", "phase_0/P0-llm-screen", id="P0-llm-screen"),
        pytest.param("p1-embed-followup.md", "phase_1/P1-embed-followup", id="P1-embed-followup"),
        pytest.param("p1-retrieval.md", "phase_1/P1-retrieval", id="P1-retrieval"),
        pytest.param("p2-assembly.md", "phase_2/P2-assembly", id="P2-assembly"),
        pytest.param("p3-agent.md", "phase_3/P3-agent", id="P3-agent"),
        pytest.param("final-comparison.md", "phase_4/final-comparison", id="final-comparison"),
    ],
)


def read_page(page):
    return (PAGES / page).read_text(encoding="utf-8")


@each_experiment
def test_summary_page_states_each_part(page, record):
    text = read_page(page)
    assert [part for part, marker in PARTS.items() if not re.search(marker, text, re.IGNORECASE | re.DOTALL)] == []


@each_experiment
def test_summary_page_links_to_its_record(page, record):
    directory = REPOSITORY / "experiments" / record
    targets = [(PAGES / target).resolve() for target in LINK_TARGET.findall(read_page(page))]
    into_record = [target for target in targets if target.is_relative_to(directory) and target.exists()]
    assert into_record != [], f"no link of {page} leads into experiments/{record}"
