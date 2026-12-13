"""Readings of a Markdown page shared by the tests of the public documents: its paragraphs outside fenced code, the
paragraphs that hold a set of markers, and its fenced code blocks. Headings, links and the collapsing of text onto one
line are tests/docs/documentation_files.py's and tests/docs/test_repository_licences.py's."""

import re

from documentation_files import blank_code_blocks
from test_repository_licences import collapse

CODE_BLOCK = re.compile(r"^[ \t]*(```|~~~)([^\n]*)\n(.*?)^[ \t]*\1", re.MULTILINE | re.DOTALL)


def read_paragraphs(text):
    """Each paragraph outside fenced code, on one line; a list without blank lines between its items is one."""
    return [collapse(part).strip() for part in re.split(r"\n[ \t]*\n", blank_code_blocks(text)) if part.strip()]


def find_paragraphs(text, *markers):
    """The paragraphs that match every marker, in any case."""
    return [
        paragraph
        for paragraph in read_paragraphs(text)
        if all(re.search(marker, paragraph, re.IGNORECASE) for marker in markers)
    ]


def read_code_blocks(text):
    """Each fenced code block, as (language, code)."""
    return [(language.strip().lower(), code) for _, language, code in CODE_BLOCK.findall(text)]
