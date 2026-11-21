"""The glossary defines the terms the P2-assembly experiment uses (.spec/p2-assembly-card.md, technical
constraints: the glossary lands before a recorded run; ticket ASM-01 criterion 2).

The glossary is read from the checkout these tests run in. Each term is defined in a paragraph that opens
with the term in bold followed by a full stop, then the definition on the same line: `**<Term>.** <definition>`.
Terms are matched in the case the ticket spells them. A line inside a fenced code block defines nothing.
"""

import re
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).parents[2]
GLOSSARY = REPOSITORY / "docs" / "CONTEXT.md"

DEFINITION_OPENER = re.compile(r"^\*\*(?P<term>[^*]+?)\.\*\*\s+\S")
FENCES = ("```", "~~~")

TERMS = [
    pytest.param("Reference policy", id="reference-policy"),
    pytest.param("Serialisation", id="serialisation"),
    pytest.param("Unquoted notation", id="unquoted-notation"),
    pytest.param("Revisit", id="revisit"),
    pytest.param("Reference depth", id="reference-depth"),
    pytest.param("Request-construction task", id="request-construction-task"),
    pytest.param("Factual task", id="factual-task"),
    pytest.param("Anchor", id="anchor"),
    pytest.param("Clearly worse", id="clearly-worse"),
    pytest.param("Clearly better", id="clearly-better"),
    pytest.param("Equivalent", id="equivalent"),
    pytest.param("Unresolved", id="unresolved"),
    pytest.param("Field reachability", id="field-reachability"),
    pytest.param("Token budget", id="token-budget"),
]


def defined_terms(text):
    """Every term a line outside fenced code defines: a bold term ending in a full stop, followed on the
    same line by definition text."""
    terms = set()
    fenced = False
    for line in text.splitlines():
        if line.lstrip().startswith(FENCES):
            fenced = not fenced
            continue
        opener = None if fenced else DEFINITION_OPENER.match(line)
        if opener is not None:
            terms.add(opener.group("term"))
    return terms


@pytest.mark.parametrize("term", TERMS)
def test_glossary_defines_the_term(term):
    terms = defined_terms(GLOSSARY.read_text(encoding="utf-8"))
    assert term in terms
