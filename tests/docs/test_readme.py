"""The README, README.md at the repository root, written for recruiters and hiring engineers first and users second.

What is read: the title `jsonrag`; the order of its parts, found by anchors (the first figure, the first code fence,
the FHIR share 18.4%, the heading "How this was built", the first table row naming MIT, the first sentence that says no
to contributions); the words of the section "How this was built"; the quoted LangChain lines and the absence of a
LangChain logo; that no score is given for MCP and that a P3 score names the reply key `requests`; the FHIR shares
beside the passes, and the link to the transfer report they are quoted from; the licence table, and the README's own
licence in it and in REUSE.toml (read by tests/docs/test_repository_licences.py's reading of its published format); the
terms beside the reservation of the paper drafts; and the links. The README is otherwise free to choose its words, so markers are read
in any case. Sections are the blocks cut at level 1 and 2 headings, with fenced code blanked first so that a comment
line in code is not read as a heading. Whether a figure is the record's own is measured by the recorded runs and is not
read.
"""

import re

import pytest
from documentation_files import README, USAGE, read_link_targets
from test_repository_licences import collapse, find_licences, read_annotations, read_collapsed

TRANSFER_REPORT = "docs/research/generalization/transfer-report.md"
SUMMARY_INDEXES = {"docs/experiments/README.md", "docs/experiments"}
SUMMARY_PAGES = (
    "docs/experiments/p0-embed-screen.md",
    "docs/experiments/p0-llm-frontier.md",
    "docs/experiments/p0-llm-screen.md",
    "docs/experiments/p1-embed-followup.md",
    "docs/experiments/p1-retrieval.md",
    "docs/experiments/p2-assembly.md",
    "docs/experiments/p3-agent.md",
)
FENCE = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", re.MULTILINE | re.DOTALL)
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)|!\[[^\]]*\]\[[^\]]*\]|<img\b[^>]*>", re.IGNORECASE)
PARAGRAPH = re.compile(r"\S.*?(?=\n[ \t]*\n|\Z)", re.DOTALL)
SENTENCE = re.compile(r"\S.*?(?:[.!?](?=\s|\Z)|\Z)", re.DOTALL)
NEGATION = r"\b(no|not|never|none|nor)\b|n't\b"
SCORE = r"\d\s*%|\b0\.\d{2,}\b"
CC_BY = r"\bCC[ -]BY[ -]4\.0\b"
# The name written otherwise than `jsonrag`: with a hyphen or an underscore, or as one word in other letter cases.
MISSPELT_NAME = re.compile(r"(?i:\bjson[-_]rag\b)|\b(?!jsonrag\b)(?i:jsonrag)\b")
# The README itself, named in a table row: README, not as the last part of a path such as docs/experiments/README.md.
THE_README = r"(?<![/\\])\bREADME\b"


def blank_code_blocks(text):
    """The text with every character of each fenced code block but its line breaks made a space, so offsets are kept and
    a comment line in code is not read as a heading or a sentence."""
    return FENCE.sub(lambda block: re.sub(r"[^\n]", " ", block.group()), text)


def split_sections(text):
    """The blocks cut at each level 1 or 2 heading outside code, as (offset, block), each running to the next."""
    blanked = blank_code_blocks(text)
    starts = [0, *(heading.start() for heading in re.finditer(r"^#{1,2}\s", blanked, re.MULTILINE))]
    ends = [*starts[1:], len(blanked)]
    return [(start, blanked[start:end]) for start, end in zip(starts, ends, strict=True)]


def read_heading_section(text, title):
    """The section under the heading with the title, at any level, up to the next heading of its level or higher; the
    empty string when no heading has the title."""
    blanked = blank_code_blocks(text)
    heading = re.search(rf"^(#{{1,6}})[ \t]+{title}[ \t]*#*[ \t]*$", blanked, re.MULTILINE | re.IGNORECASE)
    if heading is None:
        return ""
    following = re.compile(rf"^#{{1,{len(heading.group(1))}}}\s", re.MULTILINE).search(blanked, heading.end())
    return blanked[heading.start() : following.start() if following else len(blanked)]


def is_table(paragraph):
    return all(line.lstrip().startswith("|") for line in paragraph.splitlines())


def read_tables(text):
    """Each Markdown table outside code."""
    paragraphs = [paragraph.group() for paragraph in PARAGRAPH.finditer(blank_code_blocks(text))]
    return [paragraph for paragraph in paragraphs if is_table(paragraph)]


def read_units(text):
    """Each sentence of prose and each table row outside code, as (offset, text on one line)."""
    units = []
    for paragraph in PARAGRAPH.finditer(blank_code_blocks(text)):
        splitter = re.compile(r"[^\n]+") if is_table(paragraph.group()) else SENTENCE
        pieces = splitter.finditer(paragraph.group())
        units.extend((paragraph.start() + piece.start(), collapse(piece.group())) for piece in pieces)
    return units


def find_refusals_of_contributions(text):
    """The offsets of the sentences that name contributions with a negation."""
    return [
        offset
        for offset, unit in read_units(text)
        if re.search(r"\bcontribut", unit, re.IGNORECASE) and re.search(NEGATION, unit, re.IGNORECASE)
    ]


def locate_parts(text):
    """Where each part of the README starts, by its anchor; None for a part whose anchor is absent."""
    blanked = blank_code_blocks(text)
    anchors = {
        "measured result": (r"\d\s*%|\b\d+\.\d+\b", blanked),
        "short example": (r"^[ \t]*(```|~~~)", text),
        "formats": (r"18\.4\s*%", blanked),
        "how this was built": (r"^#{1,6}[ \t]+how this was built\b", blanked),
        "licence table": (r"^[ \t]*\|.*\bMIT\b", blanked),
    }
    flags = re.IGNORECASE | re.MULTILINE
    found = {part: re.search(pattern, within, flags) for part, (pattern, within) in anchors.items()}
    parts = {part: match.start() if match else None for part, match in found.items()}
    refusals = find_refusals_of_contributions(text)
    parts["status and contributions"] = refusals[0] if refusals else None
    return parts


def read_licence_table_rows(text):
    """Each row, on one line, of the tables outside code that name MIT."""
    tables = [table for table in read_tables(text) if re.search(r"\bMIT\b", table)]
    return [collapse(row) for table in tables for row in table.splitlines()]


def test_readme_title_is_jsonrag():
    text = README.read_text(encoding="utf-8")
    titles = re.findall(r"^#[ \t]+(.+?)[ \t]*#*[ \t]*$", blank_code_blocks(text), re.MULTILINE)
    assert [title.strip("`") for title in titles[:1]] == ["jsonrag"]


@pytest.mark.parametrize(
    ("earlier", "later"),
    [
        pytest.param("measured result", "short example", id="measured-result-before-short-example"),
        pytest.param("short example", "formats", id="short-example-before-formats"),
        pytest.param("formats", "how this was built", id="formats-before-how-this-was-built"),
        pytest.param("how this was built", "licence table", id="how-this-was-built-before-licence-table"),
        pytest.param("licence table", "status and contributions", id="licence-table-before-status-and-contributions"),
    ],
)
def test_readme_sections_follow_in_the_specified_order(earlier, later):
    parts = locate_parts(README.read_text(encoding="utf-8"))
    assert [part for part in (earlier, later) if parts[part] is None] == []
    assert parts[earlier] < parts[later]


@pytest.mark.parametrize(
    "marker",
    [
        pytest.param(r"\bagent", id="agent-workflow"),
        pytest.param(r"\btrailers?\b", id="commit-trailers"),
        pytest.param(r"\bissues?\b", id="issues"),
        pytest.param(r"\bproductivity\b", id="productivity-tool"),
        pytest.param(r"\bprocess\b", id="process"),
    ],
)
def test_how_this_was_built_presents_the_agent_workflow_under_a_rigorous_process(marker):
    section = collapse(read_heading_section(README.read_text(encoding="utf-8"), "How this was built"))
    assert re.search(marker, section, re.IGNORECASE)


def test_readme_calls_it_a_langchain_integration():
    assert "LangChain integration" in read_collapsed(README)


def test_readme_carries_the_line_that_it_is_not_affiliated_with_langchain():
    assert "Not affiliated with or endorsed by LangChain, Inc." in read_collapsed(README)


def test_readme_shows_no_langchain_logo():
    images = IMAGE.findall(README.read_text(encoding="utf-8"))
    assert [image for image in images if "langchain" in image.lower()] == []


def test_readme_gives_no_score_for_mcp():
    units = read_units(README.read_text(encoding="utf-8"))
    assert [unit for _, unit in units if re.search(r"\bMCP\b", unit) and re.search(SCORE, unit)] == []


def test_readme_section_quoting_a_p3_score_names_the_reply_key_requests():
    text = README.read_text(encoding="utf-8")
    sections = split_sections(text)
    quoting = [
        [section for start, section in sections if start <= offset][-1]
        for offset, unit in read_units(text)
        if re.search(r"\bP3\b", unit) and re.search(SCORE, unit)
    ]
    assert [collapse(section)[:120] for section in quoting if "`requests`" not in section] == []


def test_readme_links_to_the_transfer_report():
    assert TRANSFER_REPORT in read_link_targets(README.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "marker",
    [
        pytest.param(r"\bFHIR\b", id="fhir"),
        pytest.param(r"\bPostman\b", id="postman"),
        pytest.param(r"\bCycloneDX\b", id="cyclonedx"),
        pytest.param(r"\bSARIF\b", id="sarif"),
        pytest.param(r"\bCRDs?\b", id="crds"),
        pytest.param(r"\bpass(es|ed)?\b", id="passes"),
        pytest.param(r"\bfail(s|ed)?\b", id="fhir-failed"),
        pytest.param(r"\b2,?931\b", id="2931-questions"),
        pytest.param(r"\b43\.7\s*%", id="share-after-the-script-was-extended"),
        pytest.param(r"\b58\.0\s*%", id="share-with-the-limit-raised"),
        pytest.param(r"\b50\s*%", id="the-50-percent-mark"),
        pytest.param(r"\bdefault\b", id="mark-read-on-the-default-limit"),
        pytest.param(r"\bextend", id="script-extended"),
        pytest.param(r"\blimit\b", id="units-limit"),
        pytest.param(r"\brais", id="limit-raised"),
    ],
)
def test_readme_states_the_fhir_result_beside_the_passes(marker):
    blocks = split_sections(README.read_text(encoding="utf-8"))
    sections = [collapse(section) for _, section in blocks if re.search(r"18\.4\s*%", section)]
    assert [section for section in sections if re.search(marker, section, re.IGNORECASE)] != []


def test_readme_does_not_say_it_works_on_any_json_schema_format():
    claim = r"\b(any|every|all|arbitrary)\b[^.]{0,30}\bJSON Schema\b"
    units = read_units(README.read_text(encoding="utf-8"))
    claims = [
        unit
        for _, unit in units
        if re.search(claim, unit, re.IGNORECASE) and not re.search(NEGATION, unit, re.IGNORECASE)
    ]
    assert claims == []


@pytest.mark.parametrize(
    "marker",
    [
        pytest.param(r"\bMIT\b", id="mit"),
        pytest.param(CC_BY, id="cc-by-4.0"),
        pytest.param(r"\breserved\b", id="paper-drafts-reserved"),
    ],
)
def test_readme_licence_table_names_each_licence(marker):
    tables = [table for table in read_tables(README.read_text(encoding="utf-8")) if re.search(r"\bMIT\b", table)]
    assert [table for table in tables if re.search(marker, table, re.IGNORECASE)] != []


def test_reuse_file_puts_the_readme_under_cc_by_4_0():
    """Spec requirement 30 puts the documentation under CC BY 4.0, and the README joins that entry of REUSE.toml."""
    assert find_licences("README.md", read_annotations()) == ["CC-BY-4.0"]


def test_readme_licence_table_names_the_readme_in_the_cc_by_row():
    rows = read_licence_table_rows(README.read_text(encoding="utf-8"))
    assert [row for row in rows if re.search(CC_BY, row) and re.search(THE_README, row, re.IGNORECASE)] != []


def test_readme_licence_table_leaves_the_readme_out_of_the_mit_row():
    rows = read_licence_table_rows(README.read_text(encoding="utf-8"))
    assert [row for row in rows if re.search(r"\bMIT\b", row) and re.search(THE_README, row, re.IGNORECASE)] == []


def test_readme_says_it_takes_no_outside_contributions():
    assert find_refusals_of_contributions(README.read_text(encoding="utf-8")) != []


def test_readme_links_to_the_experiment_summary_pages():
    targets = read_link_targets(README.read_text(encoding="utf-8"))
    unlinked = [page for page in SUMMARY_PAGES if page not in targets]
    assert unlinked == [] or targets & SUMMARY_INDEXES != set(), f"unlinked summary pages: {unlinked}"


def test_readme_does_not_mention_the_agpl_dependency():
    assert re.search(r"\bAGPL", README.read_text(encoding="utf-8"), re.IGNORECASE) is None


@pytest.mark.parametrize(
    "marker",
    [
        pytest.param(r"\bdrafts?\b", id="paper-drafts"),
        pytest.param(r"\breserved\b", id="reserved"),
        pytest.param(r"\bvenue\b", id="free-for-a-venue"),
        pytest.param(r"\bmisuse\b", id="guards-against-misuse"),
        pytest.param(r"\bquote\b", id="quote"),
        pytest.param(r"\breuse\b", id="reuse"),
        pytest.param(r"\bbuild on\b", id="build-on"),
        pytest.param(r"\bask\b", id="ask"),
        pytest.param(r"\bvery likely\b", id="very-likely"),
        pytest.param(r"\byes\b", id="told-yes"),
        pytest.param(r"\bshort quotations?\b", id="short-quotations"),
        pytest.param(r"\bcredit", id="with-the-credit"),
        pytest.param(r"\bwithout asking\b", id="without-asking"),
    ],
)
def test_readme_states_the_terms_beside_the_paper_drafts_reservation(marker):
    blocks = split_sections(README.read_text(encoding="utf-8"))
    sections = [collapse(section) for _, section in blocks if re.search(r"\bvenue\b", section)]
    assert [section for section in sections if re.search(marker, section, re.IGNORECASE)] != []


def test_readme_links_to_no_skills_repository():
    text = README.read_text(encoding="utf-8")
    assert re.findall(r"github\.com/[\w.-]+/[\w.-]*skills[\w.-]*", text, re.IGNORECASE) == []


@pytest.mark.parametrize("path", [pytest.param(README, id="readme"), pytest.param(USAGE, id="usage-documentation")])
def test_documentation_prose_writes_the_name_jsonrag(path):
    """The prose: fenced and inline code, and every token holding a slash (addresses, link targets, paths), removed."""
    without_code = re.sub(r"`[^`\n]*`", " ", blank_code_blocks(path.read_text(encoding="utf-8")))
    prose = re.sub(r"\S*[/\\]\S*", " ", without_code)
    assert [match.group() for match in MISSPELT_NAME.finditer(prose)] == []
