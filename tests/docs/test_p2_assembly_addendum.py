"""The P2-assembly card in the experiment plan carries Addendum 1 as the user approved it at Gate 1 on
2026-11-19: marked approved on that date, with its sections A to N in the order the approved text gives
(.spec/p2-assembly-card.md, technical constraints: the approved card lands before a recorded run; ticket
ASM-01 criterion 1).

The experiment plan is read from the checkout these tests run in. Cards are separated by top-level
`# Experiment:` headings; within a card, sections are `## ` headings and an addendum's sub-sections are
`### ` headings. A line inside a fenced code block is never a heading.
"""

import re
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).parents[2]
EXPERIMENT_PLAN = REPOSITORY / "docs" / "research" / "json-rag" / "experiments.md"

CARD_PREFIX = "# Experiment:"
P2_ASSEMBLY_HEADING = "# Experiment: Which reference policy and serialisation should assembly use?"
ADDENDUM_1_HEADING = re.compile(r"^## .*\bAddendum 1\b")
SECTION_PREFIX = "## "
SUB_SECTION_PREFIX = "### "
FENCES = ("```", "~~~")

APPROVAL_DATE = "2026-11-19"

SECTION_TITLES = [
    "A. Question and scope",
    "B. Models and routing",
    "C. Renders",
    "D. Stage 2a (free)",
    "E. Stage 2b cells",
    "F. Tasks",
    "G. Grading",
    "H. Decision rule (replaces the card's 2b rule)",
    "I. Hypotheses (replaces the card's)",
    "J. Spend, budget and execution",
    "K. What P1's Gate 2 settled",
    "L. Follow-ups outside this card",
    "M. Rulings made while drafting (accepted by the user, 2026-11-19)",
    "N. Gate 1 rulings (the user, 2026-11-19)",
]


def markdown_lines(text):
    """Every line of a Markdown text as (line, fenced), where fenced is True for a fence delimiter and
    every line between two delimiters."""
    lines = []
    fenced = False
    for line in text.splitlines():
        delimiter = line.lstrip().startswith(FENCES)
        lines.append((line, fenced or delimiter))
        if delimiter:
            fenced = not fenced
    return lines


def heading_indexes(lines, matches):
    """The indexes of the unfenced lines that matches accepts, in order."""
    return [index for index, (line, fenced) in enumerate(lines) if not fenced and matches(line)]


def p2_assembly_card():
    """The P2-assembly card's lines, from its `# Experiment:` heading up to the next card's heading or
    the end of the plan."""
    lines = markdown_lines(EXPERIMENT_PLAN.read_text(encoding="utf-8"))
    starts = heading_indexes(lines, lambda line: line.rstrip() == P2_ASSEMBLY_HEADING)
    if len(starts) != 1:
        pytest.fail(f"expected one P2-assembly card heading in {EXPERIMENT_PLAN}, found {len(starts)}")
    start = starts[0]
    later_cards = [
        index for index in heading_indexes(lines, lambda line: line.startswith(CARD_PREFIX)) if index > start
    ]
    end = later_cards[0] if later_cards else len(lines)
    return lines[start:end]


def addendum_1():
    """Addendum 1's lines, from its `## ` heading up to the card's next `## ` heading or the card's end."""
    card = p2_assembly_card()
    starts = heading_indexes(card, lambda line: ADDENDUM_1_HEADING.match(line) is not None)
    if not starts:
        pytest.fail("the P2-assembly card has no `## ` heading naming Addendum 1")
    start = starts[0]
    later_sections = [
        index for index in heading_indexes(card, lambda line: line.startswith(SECTION_PREFIX)) if index > start
    ]
    end = later_sections[0] if later_sections else len(card)
    return card[start:end]


def lead_text(addendum):
    """The addendum's heading and the text before its first `### ` sub-section."""
    first_sub_section = heading_indexes(addendum, lambda line: line.startswith(SUB_SECTION_PREFIX))
    end = first_sub_section[0] if first_sub_section else len(addendum)
    return "\n".join(line for line, _ in addendum[:end])


def sub_sections(addendum):
    """Each `### ` sub-section of the addendum as (title, body text), in order."""
    starts = heading_indexes(addendum, lambda line: line.startswith(SUB_SECTION_PREFIX))
    ends = [*starts[1:], len(addendum)]
    return [
        (
            addendum[start][0][len(SUB_SECTION_PREFIX) :].strip(),
            "\n".join(line for line, _ in addendum[start + 1 : end]),
        )
        for start, end in zip(starts, ends, strict=True)
    ]


def test_p2_assembly_card_holds_exactly_one_addendum_1_heading():
    card = p2_assembly_card()
    headings = heading_indexes(card, lambda line: ADDENDUM_1_HEADING.match(line) is not None)
    assert len(headings) == 1


def test_addendum_1_is_marked_approved_on_2026_11_19():
    lead = lead_text(addendum_1())
    assert ("approved" in lead.lower(), APPROVAL_DATE in lead) == (True, True)


def test_addendum_1_sub_sections_are_a_to_n_in_order():
    titles = [title for title, _ in sub_sections(addendum_1())]
    assert titles == SECTION_TITLES


def test_every_addendum_1_sub_section_has_text():
    empty = [title for title, body in sub_sections(addendum_1()) if not body.strip()]
    assert empty == []
