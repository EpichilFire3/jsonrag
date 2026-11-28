"""The P3-agent card's spend line (.epf3/spec/p3-agent-card.md, Addendum 1 requirement 64; ticket #107 criterion 8):
expected spend about USD 7.5 to 8, the hard cap USD 8.00, and one pause for the cap likely.

The card is the P3-agent section of docs/research/json-rag/experiments.md, read by its path in the checkout. The section
is the lines from the first markdown heading naming P3-agent up to the next heading of the same or a higher level
(ledger ruling: the section's heading names "P3-agent" or "P3 agent"). The spend line's wording is not specified beyond
its three facts, so each is matched by what it states.
"""

import re
from pathlib import Path

import pytest

EXPERIMENTS = Path(__file__).resolve().parents[2] / "docs" / "research" / "json-rag" / "experiments.md"
CARD_HEADING = re.compile(r"^(#+)\s.*\bp3[- ]agent\b", re.IGNORECASE)


def read_card_section():
    """The P3-agent card's lines, its heading included; none when no heading names it."""
    lines = EXPERIMENTS.read_text(encoding="utf-8").splitlines()
    starts = [(i, CARD_HEADING.match(line)) for i, line in enumerate(lines)]
    found = [(i, match) for i, match in starts if match]
    if not found:
        return ""
    start, match = found[0]
    level = len(match.group(1))
    section = [lines[start]]
    for line in lines[start + 1 :]:
        heading = re.match(r"^(#+)\s", line)
        if heading and len(heading.group(1)) <= level:
            break
        section.append(line)
    return "\n".join(section)


@pytest.mark.parametrize(
    "fact",
    [
        pytest.param(r"7\.5\s*(?:to|-)\s*8\b", id="expected-spend-about-usd-7-5-to-8"),
        pytest.param(r"8\.00", id="hard-cap-usd-8-00"),
        pytest.param(r"\bpause", id="likely-pause-at-the-cap"),
    ],
)
def test_agent_card_spend_line_states_the_expected_spend_the_cap_and_the_likely_pause(fact):
    assert re.search(fact, read_card_section(), re.IGNORECASE) is not None
