"""The glossary entries for tool spec and preset name the seven tools (spec items 9 and 11): the four measured tools plus
aggregate, search and list_values.

An entry is written `**Term.** text` in docs/CONTEXT.md and may run over several lines; it ends at a blank line or at the
next entry. The tool spec entry is `**Tool spec.**` or `**Tool specs.**`; the preset entry is `**Preset.**` with at
most one word before it (`**Tools preset.**`). The spec names the three schema tools of the preset by name and the
measured four by none, so only the three are read, each as a whole word, case aside.
"""

import re
from pathlib import Path

import pytest

GLOSSARY = Path(__file__).resolve().parents[2] / "docs" / "CONTEXT.md"
PRESET_SCHEMA = ["aggregate", "list_values", "search"]
ENTRY_END = r"(?=\n[ \t]*\n|\n[ \t-]*\*\*[^*\n]+\.\*\*|\Z)"


def read_entries(term):
    """The text of every glossary entry whose term matches the pattern given."""
    entry = re.compile(rf"^[ \t-]*\*\*{term}\.\*\*(?P<text>.*?){ENTRY_END}", re.IGNORECASE | re.MULTILINE | re.DOTALL)
    return [match.group("text") for match in entry.finditer(GLOSSARY.read_text(encoding="utf-8"))]


@pytest.mark.parametrize(
    "term",
    [
        pytest.param(r"Tool specs?", id="tool-spec"),
        pytest.param(r"(?:[A-Za-z]+ )?Presets?", id="preset"),
    ],
)
def test_glossary_entry_names_the_schema_tools_of_the_preset(term):
    named = [
        [name for name in PRESET_SCHEMA if re.search(rf"\b{name}\b", text, re.IGNORECASE)]
        for text in read_entries(term)
    ]
    assert named == [PRESET_SCHEMA]
