"""The paragraphs of a Markdown page that hold a set of markers, shared by the tests of the public documents. The reading
of paragraphs outside fenced code and of fenced code blocks is tests/docs/documentation_files.py's, re-exported here for
the tests that import it from this module; headings, links and the collapsing of text onto one line are
tests/docs/documentation_files.py's and tests/docs/test_repository_licences.py's."""

import re

from documentation_files import read_code_blocks, read_paragraphs

__all__ = ["find_paragraphs", "read_code_blocks", "read_paragraphs"]


def find_paragraphs(text, *markers):
    """The paragraphs that match every marker, in any case."""
    return [
        paragraph
        for paragraph in read_paragraphs(text)
        if all(re.search(marker, paragraph, re.IGNORECASE) for marker in markers)
    ]
