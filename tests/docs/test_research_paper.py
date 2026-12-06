"""The paper, docs/research/jsonrag/paper.md: a technical report built around the measured primary claim.

The main sections are the headings at the level of the introduction's heading, found in the spec's order: introduction
and claim, background, related work and the re-checked gap, the system as built, method, experiments (one subsection
per experiment), generalization, findings with the design-against-outcome table, limitations, future work; appendices
for the corpus, the models, spend and the workflow follow. The abstract is the text before the introduction's heading.
The paper is free to choose its words, so what is read is markers the spec names, in any case: the section names, the
experiment names, the claim's figures, F-ids, format names and their labels, the limits' words, the outcome words of the
design table. Whether each figure is its cited file's own is left to the reviewer passes, by the ticket.
"""

import re

import pytest
from documentation_files import blank_code_blocks
from research_documents import PAPER, missing, read_headings, read_section
from test_repository_licences import collapse

OUTLINE = (
    ("introduction and claim", r"\bintroduction\b"),
    ("background", r"\bbackground\b"),
    ("related work and the re-checked gap", r"\brelated work\b"),
    ("the system as built", r"\bsystem\W+as\W+built\b"),
    ("method", r"\bmethods?\b"),
    ("experiments", r"\bexperiments\b"),
    ("generalization", r"\bgenerali[sz]ation\b"),
    ("findings", r"\bfindings\b"),
    ("limitations", r"\blimitations\b"),
    ("future work", r"\bfuture work\b"),
)
EXPERIMENTS = (
    "P0-embed-screen",
    "P0-llm-screen",
    "P0-llm-frontier",
    "P1-retrieval",
    "P1-embed-followup",
    "P2-assembly",
    "P3-agent",
)
OUTCOME = r"\b(kept|changed|dropped|never measured)\b"


def figure(value):
    """A figure written as given, not part of a longer number."""
    return rf"(?<![\d.,]){re.escape(value)}(?![\d])"


# The primary claim's figures: +13.3 on W-GURU and +10.4 on W-BIG for whole-operation units; DeepSeek 57.3 against
# 17.3 and gpt-oss-20b 44.0 against 34.7 for handing the Context over once; and its scope, OpenAPI.
CLAIM = (
    figure("13.3"),
    figure("10.4"),
    figure("57.3"),
    figure("17.3"),
    figure("44.0"),
    figure("34.7"),
    r"\bOpenAPI\b",
)
# The introduction also gives the size of the descriptions (612 to 1,272 operations) and the findings the claim rests on.
INTRODUCTION_CLAIM = (*CLAIM, figure("612"), r"(?<![\d.,])1,?272(?![\d])", r"\bF3\b", r"\bF4\b", r"\bF5\b", r"\bF7\b")


def locate_outline(text):
    """The offset of each main section's heading, by name, in the spec's order: each found among the headings at the
    introduction heading's level, after the one before it."""
    headings = read_headings(text)
    introductions = [heading for heading in headings if re.search(OUTLINE[0][1], heading[2], re.IGNORECASE)]
    level = introductions[0][1] if introductions else 0
    found = {}
    for offset, heading_level, title in headings:
        name, marker = OUTLINE[min(len(found), len(OUTLINE) - 1)]
        if heading_level == level and name not in found and re.search(marker, title, re.IGNORECASE):
            found[name] = offset
    return found


def read_main_section(name):
    text = PAPER.read_text(encoding="utf-8")
    return read_section(text, locate_outline(text)[name])


def read_abstract():
    """The text before the introduction's heading, code blanked."""
    text = PAPER.read_text(encoding="utf-8")
    return blank_code_blocks(text)[: locate_outline(text)["introduction and claim"]]


def read_appendix_headings():
    """The titles of the headings after the future work heading."""
    text = PAPER.read_text(encoding="utf-8")
    start = locate_outline(text)["future work"]
    return [title for offset, _, title in read_headings(text) if offset > start]


def read_workflow_appendix():
    """The appendix under the first heading after future work that names the workflow, on one line."""
    text = PAPER.read_text(encoding="utf-8")
    start = locate_outline(text)["future work"]
    offsets = [
        offset
        for offset, _, title in read_headings(text)
        if offset > start and re.search(r"\bworkflow\b", title, re.IGNORECASE)
    ]
    return collapse(read_section(text, offsets[0]))


def read_design_tables():
    """Each Markdown table of the findings section (a run of consecutive lines starting with |) whose header has an
    outcome column, as its list of rows: header, separator, then the body."""
    tables = re.findall(r"(?:^[ \t]*\|[^\n]*(?:\n|$))+", read_main_section("findings"), re.MULTILINE)
    rows = [table.strip().splitlines() for table in tables]
    return [table for table in rows if re.search(r"\boutcome\b", table[0], re.IGNORECASE)]


def test_paper_title_is_the_working_title():
    titles = [title for _, level, title in read_headings(PAPER.read_text(encoding="utf-8")) if level == 1]
    stated = "What Matters When Agents Read Large API Specifications"
    assert [stated.lower() in collapse(title).lower() for title in titles[:1]] == [True], titles[:1]


def test_paper_main_body_follows_the_outline_in_order():
    assert list(locate_outline(PAPER.read_text(encoding="utf-8"))) == [name for name, _ in OUTLINE]


@pytest.mark.parametrize("experiment", EXPERIMENTS)
def test_experiments_section_has_one_subsection_per_experiment(experiment):
    section = read_main_section("experiments")
    titles = [title for _, _, title in read_headings(section)[1:]]
    naming = [title for title in titles if re.search(rf"\b{re.escape(experiment)}\b", title)]
    assert len(naming) == 1, titles


def test_paper_has_the_four_appendices_after_future_work():
    titles = " | ".join(read_appendix_headings())
    assert missing((r"\bcorpus\b", r"\bmodels?\b", r"\bspend", r"\bworkflow\b"), titles) == [], titles


def test_workflow_appendix_describes_the_agent_driven_workflow():
    # Rules written before the run: the word "pre-registered" or a description of it.
    written_before = r"\bpre-?regist|\bwritten before\b|\bbefore (it|they|each experiment|an experiment) runs?\b"
    markers = (written_before, r"\bcards?\b", r"\bgates?\b", r"\bspend\b", r"\bco-?author")
    assert missing(markers, read_workflow_appendix()) == []


def test_workflow_appendix_states_the_use_of_ai():
    assert re.search(r"\bAI\b", read_workflow_appendix())


def test_abstract_states_the_primary_claim_with_its_numbers_and_scope():
    assert missing(CLAIM, collapse(read_abstract())) == []


def test_introduction_states_the_primary_claim_with_its_numbers_scope_and_findings():
    assert missing(INTRODUCTION_CLAIM, collapse(read_main_section("introduction and claim"))) == []


def test_abstract_gives_the_repaired_reading_beside_the_strict_tools_alone_gap():
    """Second commit: the strict figures, labelled strict, are followed by the repaired reading's figures."""
    assert missing((r"\bstrict(ly)?\b", r"\brepaired\b"), collapse(read_abstract())) == []


def test_introduction_gives_the_repaired_reading_beside_the_strict_tools_alone_gap():
    """Second commit: as in the abstract, in the introduction and claim section."""
    assert missing((r"\bstrict(ly)?\b", r"\brepaired\b"), collapse(read_main_section("introduction and claim"))) == []


def test_generalization_section_reports_the_formats_in_the_specified_order():
    """Postman first, then SBOM, SARIF and CRDs, then FHIR, by the first mention of each."""
    section = read_main_section("generalization")
    formats = {
        "Postman": r"\bPostman\b",
        "SBOM": r"\b(SBOM|CycloneDX)\b",
        "SARIF": r"\bSARIF\b",
        "CRDs": r"\bCRDs?\b",
        "FHIR": r"\bFHIR\b",
    }
    first = {name: re.search(marker, section, re.IGNORECASE) for name, marker in formats.items()}
    order = sorted(first, key=lambda name: first[name].start() if first[name] else len(section))
    assert (order[0], sorted(order[1:4]), order[4]) == ("Postman", ["CRDs", "SARIF", "SBOM"], "FHIR")


def test_generalization_section_labels_each_format_result():
    """Postman: -0.50 points on a format derive was tuned on, citing the adapter guide, noting the transfer report calls
    it untuned; SBOM, SARIF and CRDs: question answering on hand-edited mappings; FHIR: 43.7% against a 50% mark."""
    markers = (
        r"[-−]\s?0\.50\b",
        r"\btuned\b",
        r"\b(un-?tuned|not tuned)\b",
        r"ADAPTERS\.md|\badapter guide\b",
        r"\bhand[- ]edit",
        r"\bquestion answering\b",
        r"\b43\.7\s*%",
        r"\b50\s*%",
    )
    assert missing(markers, collapse(read_main_section("generalization"))) == []


def test_paper_names_fhir_only_in_generalization_and_limitations():
    text = PAPER.read_text(encoding="utf-8")
    blanked = blank_code_blocks(text)
    found = locate_outline(text)
    spans = [
        (found[name], found[name] + len(read_section(text, found[name]))) for name in ("generalization", "limitations")
    ]
    outside = [
        collapse(blanked[max(match.start() - 60, 0) : match.end() + 60])
        for match in re.finditer(r"\bFHIR\b", blanked, re.IGNORECASE)
        if not any(start <= match.start() < end for start, end in spans)
    ]
    assert outside == []


@pytest.mark.parametrize(
    "markers",
    [
        pytest.param((r"\bshipped\b", r"\bdefaults?\b"), id="shipped-defaults-never-run-through-assembly-or-agent"),
        pytest.param((r"\brepair parser\b",), id="repair-parser-written-after-results"),
        pytest.param((r"\bfrontier\b", r"\bagent"), id="no-frontier-model-in-an-agent-arm"),
        pytest.param((r"\bLLM\b", r"\b72(\.0)?\s*%", r"\b36(\.0)?\s*%"), id="llm-written-queries-72-against-36"),
        pytest.param((r"\bOpenAPI\b",), id="primary-claim-covers-openapi-only"),
        pytest.param((r"\btuned\b", r"\bFHIR\b", r"\bheld[- ]out\b"), id="generalization-beyond-tuned-formats"),
    ],
)
def test_limitations_section_names_each_specified_limit(markers):
    assert missing(markers, collapse(read_main_section("limitations"))) == []


def test_design_table_lists_the_query_planner_and_the_result_assembly_rules():
    rows = " | ".join(row for table in read_design_tables() for row in table)
    # The planner is the survey's section 11.4 and the result-assembly rules its section 11.5; a row names either.
    planner = r"§\s*11\.4\b|\bplanner\b"
    assembly = r"§\s*11\.5\b|\bassembly\b"
    assert missing((planner, assembly), rows) == [], rows


def test_design_table_gives_every_element_an_outcome():
    tables = read_design_tables()
    bodies = [row for rows in tables for row in rows[2:]]
    lacking = [row for row in bodies if not re.search(OUTCOME, row, re.IGNORECASE)]
    assert (len(tables), lacking) == (1, [])


def test_design_table_has_a_source_column():
    headers = [rows[0] for rows in read_design_tables()]
    assert [bool(re.search(r"\bsources?\b", header, re.IGNORECASE)) for header in headers] == [True], headers


def test_findings_section_cites_the_claim_findings_by_f_id():
    markers = (r"\bF3\b", r"\bF4\b", r"\bF5\b", r"\bF7\b")
    assert missing(markers, read_main_section("findings")) == []


def test_background_and_related_work_cite_the_survey_document():
    sections = read_main_section("background") + read_main_section("related work and the re-checked gap")
    # The survey by its file name, or by its short name with a section number ("[Survey §3.1"), which Appendix A maps.
    assert re.search(r"survey-2026-11-07|\bSurvey\s+(§|sections?\b)\s*\d", sections, re.IGNORECASE)


def test_background_and_related_work_cite_the_claim_ledger_by_claim_id():
    """A claim id is a row id of claims.md: C01 to C30, T<n>-<three digits>, or RC-<three digits> for the re-check."""
    sections = read_main_section("background") + read_main_section("related work and the re-checked gap")
    assert re.findall(r"\b(?:C\d{2}|T\d-\d{3}|RC-\d{3})\b", sections) != []
