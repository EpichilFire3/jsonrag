"""The measurements document, docs/research/jsonrag/measurements.md, written in the second commit of the paper rework.

The approved runs are made at one code head of the integration branch, and the document records, for each number, the
code head and the command that produced it; the paper cites the document for every re-measured figure. A code head is
read as a hexadecimal commit name of 7 to 40 characters on a line that says head or commit; one head means every such
name is a shortening of the same one. Of the approved runs' commands, the recall parity file is named by its path,
tests/retriever/test_recall_parity.py. Which figures were re-measured, and whether each matches its run, is left to the
reviewer pass, by the ticket.
"""

import re

from research_documents import MEASUREMENTS, PAPER

COMMIT_NAME = re.compile(r"\b(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b")


def read_code_heads():
    """The commit names on the document's lines that say head or commit, in order."""
    document = MEASUREMENTS.read_text(encoding="utf-8")
    lines = [line for line in document.splitlines() if re.search(r"\b(head|commit)\b", line, re.IGNORECASE)]
    return [name for line in lines for name in COMMIT_NAME.findall(line)]


def test_measurements_document_names_one_code_head():
    names = read_code_heads()
    heads = {name for name in names if not any(other != name and other.startswith(name) for other in names)}
    assert len(heads) == 1, names


def test_measurements_document_names_the_recall_parity_command():
    assert "test_recall_parity.py" in MEASUREMENTS.read_text(encoding="utf-8")


def test_paper_cites_the_measurements_document():
    assert re.search(r"\bmeasurements\.md\b", PAPER.read_text(encoding="utf-8"))
