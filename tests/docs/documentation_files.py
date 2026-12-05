"""The README and the usage documentation, as paths from the repository root, and the reading of their link targets,
shared by tests/docs/test_readme.py and tests/docs/test_usage_documentation.py. The repository root and the collapsing
of text onto one line are tests/docs/test_repository_licences.py's.
"""

import posixpath
import re

from test_repository_licences import ROOT

README = ROOT / "README.md"
USAGE = ROOT / "docs" / "USAGE.md"
LINK_TARGET = re.compile(r"\](?:\(|:\s*)<?([^)\s>#]+)")


def read_link_targets(text):
    """Each link target as a path from the repository root: a relative target normalised, a GitHub address of a file of
    this repository cut to its path."""
    targets = set()
    for target in LINK_TARGET.findall(text):
        on_github = re.match(r"https?://github\.com/[^/]+/[^/]+/(?:blob|tree)/[^/]+/(.+)", target)
        targets.add(posixpath.normpath(on_github.group(1) if on_github else target))
    return targets
