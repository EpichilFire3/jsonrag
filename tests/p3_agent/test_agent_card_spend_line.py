"""The P3-agent card's spend line (.epf3/spec/p3-agent-card.md, Addendum 1 requirement 64; ticket #107 criterion 8):
expected spend about USD 7.5 to 8, the hard cap USD 8.50 (raised from 8.00 at Gate 1), and a pause for the cap.

The card is the P3-agent section of docs/research/json-rag/experiments.md, read by its path in the checkout. The section
is the "Experiment:" heading whose section holds the line "Slug: P3-agent", up to the next heading of the same or a
higher level (the card's heading is "Experiment: Implicit context injection, explicit retrieval tools, or both?"; it
does not name P3-agent, its Slug line does). The spend line's wording is not specified beyond its three facts, so each
is matched by what it states.
"""

import re
from pathlib import Path

import pytest

EXPERIMENTS = Path(__file__).resolve().parents[2] / "docs" / "research" / "json-rag" / "experiments.md"
CARD_HEADING = re.compile(r"^(#+)\s+Experiment:", re.IGNORECASE)
HEADING = re.compile(r"^(#+)\s")
SLUG_LINE = re.compile(r"^[\s*_>`-]*Slug:[\s*_`]*P3-agent\b", re.IGNORECASE)


def sections(lines):
    """Each "Experiment:" heading's section: its lines, heading included, to the next heading of the same or higher level."""
    found = []
    for start, line in enumerate(lines):
        match = CARD_HEADING.match(line)
        if not match:
            continue
        level = len(match.group(1))
        section = [line]
        for following in lines[start + 1 :]:
            heading = HEADING.match(following)
            if heading and len(heading.group(1)) <= level:
                break
            section.append(following)
        found.append(section)
    return found


def read_card_section():
    """The P3-agent card's lines, its heading included; empty when no "Experiment:" section has the P3-agent Slug line."""
    lines = EXPERIMENTS.read_text(encoding="utf-8").splitlines()
    for section in sections(lines):
        if any(SLUG_LINE.match(line) for line in section):
            return "\n".join(section)
    return ""


@pytest.mark.parametrize(
    "fact",
    [
        pytest.param(r"7\.5\s*(?:to|-)\s*8\b", id="expected-spend-about-usd-7-5-to-8"),
        pytest.param(r"8\.50", id="hard-cap-usd-8-50"),
        pytest.param(r"\bpause", id="likely-pause-at-the-cap"),
    ],
)
def test_agent_card_spend_line_states_the_expected_spend_the_cap_and_the_likely_pause(fact):
    assert re.search(fact, read_card_section(), re.IGNORECASE) is not None
