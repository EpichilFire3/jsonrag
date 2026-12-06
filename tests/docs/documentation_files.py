"""The README and the usage documentation, as paths from the repository root, the reading of their link targets, and the
reading of headings outside fenced code, shared by tests/docs/test_readme.py, tests/docs/test_usage_documentation.py and
tests/docs/research_documents.py. The repository root and the collapsing of text onto one line are
tests/docs/test_repository_licences.py's.
"""

import posixpath
import re

from test_repository_licences import ROOT

README = ROOT / "README.md"
USAGE = ROOT / "docs" / "USAGE.md"
LINK_TARGET = re.compile(r"\](?:\(|:\s*)<?([^)\s>#]+)")
FENCE = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", re.MULTILINE | re.DOTALL)
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", re.MULTILINE)


def blank_code_blocks(text):
    """The text with every character of each fenced code block but its line breaks made a space, so offsets and line
    numbers are kept and a comment line in code is not read as a heading or a sentence."""
    return FENCE.sub(lambda block: re.sub(r"[^\n]", " ", block.group()), text)


def read_link_targets(text):
    """Each link target as a path from the repository root: a relative target normalised, a GitHub address of a file of
    this repository cut to its path."""
    targets = set()
    for target in LINK_TARGET.findall(text):
        on_github = re.match(r"https?://github\.com/[^/]+/[^/]+/(?:blob|tree)/[^/]+/(.+)", target)
        targets.add(posixpath.normpath(on_github.group(1) if on_github else target))
    return targets
