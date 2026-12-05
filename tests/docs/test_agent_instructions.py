"""The repository's instructions for agents, CLAUDE.md, say that the recall parity file runs once before each
merge into main.

The instructions are free to choose their words. What is read is the file's name, the branch, and the words once,
before and merge, all in one paragraph or list item, in any case.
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
