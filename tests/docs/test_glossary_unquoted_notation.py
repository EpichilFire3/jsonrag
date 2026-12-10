"""The glossary entry for unquoted notation names the list-length comment, `# N items` (spec Behaviour 5 and item 11).

An entry is written `**Term.** text` in docs/CONTEXT.md and may run over several lines; it ends at a blank line or at the
next entry. Only the comment's presence in the entry is read, case aside.
"""

import re
from pathlib import Path

GLOSSARY = Path(__file__).resolve().parents[2] / "docs" / "CONTEXT.md"
UNQUOTED_ENTRY = re.compile(
    r"^[ \t-]*\*\*Unquoted notation\.\*\*(?P<text>.*?)(?=\n[ \t]*\n|\n[ \t-]*\*\*[^*\n]+\.\*\*|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)


def test_unquoted_notation_entry_names_the_list_length_comment():
    entries = [match.group("text") for match in UNQUOTED_ENTRY.finditer(GLOSSARY.read_text(encoding="utf-8"))]
    assert ["# n items" in entry.lower() for entry in entries] == [True]
