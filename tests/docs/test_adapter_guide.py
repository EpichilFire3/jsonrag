"""The adapter guide, docs/ADAPTERS.md, says that draft 3 is refused and that the local files a metaschema references are
checked, and its status note counts the shipped mappings that exist. The guide is free to choose its words, so only the
facts are read: the dialect's name in any case and spelling of its number, the check of a referenced file in either
voice, and the number the status note gives."""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADAPTER_GUIDE = ROOT / "docs" / "ADAPTERS.md"
KNOWN_RETRIEVERS = ROOT / "src" / "jsonrag" / "known_retrievers.py"
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def read_guide() -> str:
    return ADAPTER_GUIDE.read_text(encoding="utf-8")


def read_status_note() -> str:
    found = re.search(r"^Status:.*?(?=\n\n)", read_guide(), re.MULTILINE | re.DOTALL)
    assert found, "the guide has no status note"
    return " ".join(found.group(0).split())


def count_shipped_classes() -> int:
    """The classes of the shipped mappings, read from the module's source: importing it needs the downloaded
    metaschemas."""
    tree = ast.parse(KNOWN_RETRIEVERS.read_text(encoding="utf-8"))
    return sum(
        isinstance(node, ast.ClassDef) and any(ast.unparse(base).endswith("Retriever") for base in node.bases)
        for node in tree.body
    )


def test_adapter_guide_says_draft_3_is_refused():
    assert re.search(r"draft[ -]?0?3\b", read_guide(), re.IGNORECASE)


def test_adapter_guide_says_referenced_local_files_are_checked():
    assert re.search(
        r"files? (?:it|that the metaschema) references (?:is|are) checked|referenced (?:local )?files? (?:is|are) checked",
        " ".join(read_guide().split()),
        re.IGNORECASE,
    )


def test_status_note_counts_the_shipped_mappings_that_exist():
    stated = re.search(r"\b(\w+) shipped mappings\b", read_status_note())
    assert stated, "the status note names no count of shipped mappings"
    assert NUMBERS.get(stated.group(1).lower()) == count_shipped_classes()
