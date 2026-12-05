"""The usage documentation, docs/USAGE.md, kept apart from the README: the Python surface, the LangChain integration, the
saved build and the MCP server; building at start-up and never inside a request; installation from the Git address with
the extras `jsonrag[langchain]` and `jsonrag[mcp]`; and `python -m jsonrag.download_metaschemas` as a step run once
after installing and before a shipped class is imported.

The guide is free to choose its words, so what is read is the quoted extras and command, a `git+` address of the
repository (github.com/EpichilFire3/json-rag, or jsonrag once the repository is renamed), and markers in any case. Where
the step stands is read by line: after the first line that installs from the Git address, before the first line that
imports jsonrag.
"""

import re

import pytest
from documentation_files import README, USAGE, read_link_targets
from test_repository_licences import ROOT, collapse

GIT_ADDRESS = r"git\+(?:https://|ssh://git@)github\.com[/:]EpichilFire3/json-?rag\b"
COMMAND = "python -m jsonrag.download_metaschemas"
IMPORT = r"^\s*(?:>>>\s*)?(?:from\s+jsonrag[\w.]*\s+import\b|import\s+jsonrag\b)"


def find_lines(pattern, text):
    """The numbers of the lines that match the pattern."""
    return [number for number, line in enumerate(text.splitlines()) if re.search(pattern, line)]


def test_readme_links_to_the_separate_usage_documentation():
    targets = read_link_targets(README.read_text(encoding="utf-8"))
    assert [target for target in targets if target == "docs/USAGE.md" and (ROOT / target).is_file()] == [
        "docs/USAGE.md"
    ]


def test_usage_says_to_build_at_start_up_never_inside_a_request():
    markers = (r"\bbuil", r"\bstart[- ]?up\b", r"\bnever\b", r"\brequests?\b")
    paragraphs = [collapse(paragraph) for paragraph in re.split(r"\n\s*\n", USAGE.read_text(encoding="utf-8"))]
    stating = [paragraph for paragraph in paragraphs if all(re.search(m, paragraph, re.IGNORECASE) for m in markers)]
    assert stating != [], f"no paragraph holds all of {markers}"


@pytest.mark.parametrize("extra", ["jsonrag[langchain]", "jsonrag[mcp]"])
def test_usage_installs_each_extra_from_the_git_address(extra):
    lines = USAGE.read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if extra in line and re.search(GIT_ADDRESS, line)] != []


@pytest.mark.parametrize(
    "marker",
    [
        pytest.param(IMPORT, id="python-surface"),
        pytest.param(r"\blangchain\b", id="langchain-integration"),
        pytest.param(r"\bsav(?:e|ed|es|ing)\b\W+(?:\w+\W+){0,3}?builds?\b", id="saved-build"),
        pytest.param(r"\bMCP\b", id="mcp-server"),
    ],
)
def test_usage_covers_each_surface(marker):
    assert re.search(marker, USAGE.read_text(encoding="utf-8"), re.IGNORECASE | re.MULTILINE)


def test_usage_gives_the_metaschema_download_command():
    assert COMMAND in USAGE.read_text(encoding="utf-8")


def test_usage_gives_the_metaschema_step_after_installing():
    text = USAGE.read_text(encoding="utf-8")
    installs = find_lines(GIT_ADDRESS, text)
    assert installs != [], "no line installs from the Git address"
    assert [number for number in find_lines(re.escape(COMMAND), text) if number > installs[0]] != []


def test_usage_gives_the_metaschema_step_before_the_first_import():
    text = USAGE.read_text(encoding="utf-8")
    imports = find_lines(IMPORT, text)
    assert imports != [], "no line imports jsonrag"
    assert [number for number in find_lines(re.escape(COMMAND), text) if number < imports[0]] != []
