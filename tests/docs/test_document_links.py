"""Every relative link and anchor of the public documents resolves.

A link is an inline Markdown link, a reference definition, or an href or src of HTML, outside fenced and inline code. A
relative target is read from the directory of its document. An anchor is read where the target is a Markdown file: it is
the address GitHub gives a heading (lower case, punctuation dropped, spaces as hyphens, and -1, -2 on a repeat), or an
id or name written in HTML. Addresses on other hosts are not read.
"""

import re
from urllib.parse import unquote

from documentation_files import HEADING, blank_code_blocks
from test_repository_licences import ROOT

DOCUMENTS = (
    "README.md",
    "docs/USAGE.md",
    "docs/ADAPTERS.md",
    "docs/ARCHITECTURE.md",
    "docs/CONTEXT.md",
    "docs/FINDINGS.md",
    "docs/MISTAKES.md",
    "docs/process-example.md",
    "docs/research/jsonrag/paper.md",
    "docs/research/jsonrag/core-benchmark.md",
    "docs/research/jsonrag/measurements.md",
    "docs/research/generalization/transfer-report.md",
    "docs/research/generalization/results/postman-transfer.md",
    "eval/corpus/README.md",
)
TARGET = re.compile(
    r"""\]\(\s*<?([^)\s>]+)|^[ ]{0,3}\[[^\]]+\]:\s*<?([^\s>]+)|\b(?:href|src)="([^"]+)\"""",
    re.MULTILINE,
)
ELSEWHERE = re.compile(r"[a-z][a-z0-9+.-]*:|//", re.IGNORECASE)


def list_documents():
    return [*(ROOT / name for name in DOCUMENTS), *sorted((ROOT / "docs" / "experiments").glob("*.md"))]


def read_relative_targets(path):
    """Each link target of the document that is not on another host."""
    text = re.sub(r"`[^`\n]*`", "", blank_code_blocks(path.read_text(encoding="utf-8")))
    targets = ["".join(groups) for groups in TARGET.findall(text)]
    return [target for target in targets if not ELSEWHERE.match(target)]


def read_anchors(path):
    """The anchors of a Markdown file: one for each heading, and each id or name written in HTML."""
    text = path.read_text(encoding="utf-8")
    anchors = set(re.findall(r'\b(?:id|name)="([^"]+)"', text))
    seen = {}
    for _, title in HEADING.findall(blank_code_blocks(text)):
        shown = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", title)
        slug = re.sub(r"[^\w\- ]", "", shown.lower()).replace(" ", "-")
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        anchors.add(f"{slug}-{count}" if count else slug)
    return anchors


def resolves(document, target):
    """Whether the target names a file or directory of the repository and, in a Markdown file, one of its anchors."""
    location, _, anchor = unquote(target).partition("#")
    path = (document.parent / location).resolve() if location else document
    if not path.exists():
        return False
    return not anchor or path.suffix != ".md" or anchor in read_anchors(path)


def test_every_relative_link_and_anchor_of_the_documents_resolves():
    links = [(document, target) for document in list_documents() for target in read_relative_targets(document)]
    assert links != []
    broken = [(str(path.relative_to(ROOT)), target) for path, target in links if not resolves(path, target)]
    assert broken == []
