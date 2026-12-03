"""The glossary, docs/CONTEXT.md, has an entry for each term of the code that ticket #130 names (core-promotion spec,
Addendum 11, Verification). An entry is written `**Term.** text`. No source gives the words of an entry, so only its
presence and that it has a text are read.
"""

import re
from pathlib import Path

import pytest

GLOSSARY = Path(__file__).resolve().parents[2] / "docs" / "CONTEXT.md"


@pytest.mark.parametrize("term", ["Match", "Stub", "Share", "Best view", "Weighted reciprocal rank fusion", "Ranking"])
def test_glossary_defines_the_terms_of_the_code(term):
    entry = re.compile(rf"^[ \t-]*\*\*{term}\.\*\*[ \t]+\S", re.IGNORECASE | re.MULTILINE)
    assert len(entry.findall(GLOSSARY.read_text(encoding="utf-8"))) == 1
