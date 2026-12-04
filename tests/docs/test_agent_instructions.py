"""The repository's instructions for agents, CLAUDE.md, say that the recall parity file runs once before each merge into main
(generalization spec, Addendum 2, Behaviour 64; ticket criterion 1).

No source gives the words. What is read is the file the ticket names and the branch, in one line or list item, any case.
"""

import re
from pathlib import Path

INSTRUCTIONS = Path(__file__).resolve().parents[2] / "CLAUDE.md"


def read_items():
    """The list items and paragraphs of the instructions, each with its continuation lines."""
    return re.split(r"\n(?=- )|\n\s*\n", INSTRUCTIONS.read_text(encoding="utf-8"))


def test_agent_instructions_run_the_recall_parity_file_once_before_each_merge_into_main():
    markers = (r"test_recall_parity\.py", r"\bonce\b", r"\bbefore\b", r"\bmerge\b", r"\bmain\b")
    stating = [item for item in read_items() if all(re.search(marker, item, re.IGNORECASE) for marker in markers)]
    assert stating != [], f"no item of {INSTRUCTIONS.name} holds all of {markers}"
