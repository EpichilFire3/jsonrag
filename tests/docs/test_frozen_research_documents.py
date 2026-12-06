"""The frozen originals of the paper rework: the survey, the experiment plan, the matrix and the claim ledger.

The 2026-11-07 paper is kept as docs/research/jsonrag/survey-2026-11-07.md, moved by rename so its history follows it,
its text unchanged below one banner line at the top that names the new paper (paper.md). The experiment plan, the
matrix and the claim ledger only gain lines: a status header, which is the first added run, saying the document is
frozen, the date of its content, and that "paper" inside it means the survey; one status line per card in the plan;
and, in the matrix and the claim ledger, a dated re-check section appended at the end, covering the gap claim with
sources and access dates. A card's section runs from its heading, "Experiment: <its question>" (the heading does not
name the card's id), to the next heading of its level or higher. The documents are free to choose their words, so what
is read is markers the spec names, in any case: ran, not run, frozen, pre-registered, gap, access, the dates, the
experiment names, the survey's name, and each ran card's record directory and summary page.

The findings log, docs/FINDINGS.md, stays live: its one reference to the old paper's section 11.9 points at the survey,
and otherwise it only gains lines, none about FHIR (Addendum 2: "Nothing about FHIR").

The survey's history follows the old paper's: git log --follow pairs paper.md with the survey. Git marks that commit R
(rename) or, because the new paper takes the old path in the same commit, C (copy); either is the history following.
"""

import re

import pytest
from research_documents import (
    CLAIM_LEDGER,
    EXPERIMENT_PLAN,
    FINDINGS_LOG,
    MATRIX,
    PAPER,
    SURVEY,
    git,
    match_lines,
    missing,
    read_added_runs,
    read_before_the_rework,
    read_heading_lines,
)
from test_repository_licences import ROOT

DATE = r"\b20\d\d-\d\d-\d\d\b"
SURVEY_NAME = r"survey-2026-11-07"

each_frozen_document = pytest.mark.parametrize(
    "document",
    [
        pytest.param(EXPERIMENT_PLAN, id="experiment-plan"),
        pytest.param(MATRIX, id="matrix"),
        pytest.param(CLAIM_LEDGER, id="claim-ledger"),
    ],
)
each_rechecked_document = pytest.mark.parametrize(
    "document", [pytest.param(MATRIX, id="matrix"), pytest.param(CLAIM_LEDGER, id="claim-ledger")]
)
# Each card begins with a level 1 heading "Experiment: <its question>", which does not name the card's id.
QUESTIONS = {
    "P0-embed-screen": "Does the embedding model change which chunk unit wins?",
    "P0-llm-screen": "Do LLMs of different capability respond to assembly choices the same way?",
    "P0-llm-frontier": "Does a frontier model respond to assembly choices the way the carried open models do?",
    "P1-retrieval": "Which retrieval configuration gives the best operation recall per injected token?",
    "P2-assembly": "Which reference policy and serialisation should assembly use?",
    "P3-agent": "Implicit context injection, explicit retrieval tools, or both?",
    "P4-enum-guard": "Strict tool schemas or validate-and-return against enum hallucination?",
    "P4-postman-normalise": "Normalise Postman collections natively or via conversion to OpenAPI-like records?",
    "P4-mvp-store": "Which store for the MVP index?",
}
RAN_CARDS = [
    pytest.param("P0-embed-screen", "phase_0/P0-embed-screen", "p0-embed-screen.md", id="P0-embed-screen"),
    pytest.param("P0-llm-screen", "phase_0/P0-llm-screen", "p0-llm-screen.md", id="P0-llm-screen"),
    pytest.param("P0-llm-frontier", "phase_0/P0-llm-frontier", "p0-llm-frontier.md", id="P0-llm-frontier"),
    pytest.param("P1-retrieval", "phase_1/P1-retrieval", "p1-retrieval.md", id="P1-retrieval"),
    pytest.param("P2-assembly", "phase_2/P2-assembly", "p2-assembly.md", id="P2-assembly"),
    pytest.param("P3-agent", "phase_3/P3-agent", "p3-agent.md", id="P3-agent"),
]
UNRUN_CARDS = ["P4-enum-guard", "P4-mvp-store", "P4-postman-normalise"]


def read_below_the_banner(text):
    """The text after the first line, and after one blank line that follows it."""
    lines = text.splitlines(keepends=True)
    skipped = 2 if len(lines) > 1 and not lines[1].strip() else 1
    return "".join(lines[skipped:])


def read_card_runs(card):
    """The added runs of the experiment plan that start inside the card's section: from the card's heading,
    "Experiment: <its question>", to the next heading of its level or higher."""
    after = EXPERIMENT_PLAN.read_text(encoding="utf-8")
    headings = read_heading_lines(after)
    title = f"Experiment: {QUESTIONS[card]}"
    named = [(number, level) for number, level, heading in headings if heading.strip() == title]
    assert len(named) == 1, f"{len(named)} headings read {title!r}"
    start, level = named[0]
    ends = [number for number, other, _ in headings if number > start and other <= level]
    end = ends[0] if ends else len(after.splitlines())
    runs = read_added_runs(read_before_the_rework(EXPERIMENT_PLAN), after)
    return [text for first, _, text in runs if start < first < end]


def test_survey_is_the_last_old_paper_with_one_banner_line_on_top():
    before = read_before_the_rework(PAPER)
    assert read_below_the_banner(SURVEY.read_text(encoding="utf-8")) == before


def test_survey_banner_names_the_new_paper_as_successor():
    banner = SURVEY.read_text(encoding="utf-8").splitlines()[0]
    assert re.search(r"\bpaper\.md\b", banner, re.IGNORECASE), banner


def test_survey_history_follows_the_old_paper():
    """git log --follow lists the commit that moved paper.md to the survey, marked R or C, with both paths."""
    survey, paper = SURVEY.relative_to(ROOT).as_posix(), PAPER.relative_to(ROOT).as_posix()
    log = git("log", "--follow", "--diff-filter=RC", "--name-status", "--format=", "--", survey)
    moves = {tuple(line.split("\t")[1:]) for line in log.splitlines() if line[:1] in ("R", "C")}
    assert (paper, survey) in moves, log


def test_findings_log_points_its_section_11_9_reference_at_the_survey():
    lines = [line for line in FINDINGS_LOG.read_text(encoding="utf-8").splitlines() if re.search(r"\b11\.9\b", line)]
    assert [bool(re.search(SURVEY_NAME, line)) for line in lines] == [True], lines


def read_findings_log_before():
    """The findings log as it was before the rework, without its line holding the section 11.9 reference, which the
    rework repoints."""
    return "\n".join(line for line in read_before_the_rework(FINDINGS_LOG).splitlines() if "11.9" not in line)


def test_findings_log_keeps_every_line_but_the_section_11_9_reference():
    """The log's own rule: an entry is never deleted; a later result is a line added under it."""
    lost = match_lines(read_findings_log_before(), FINDINGS_LOG.read_text(encoding="utf-8"))[1]
    assert lost[:1] == [], f"first line of the findings log no longer in place: {lost[:1]}"


def test_findings_log_gains_nothing_about_fhir():
    runs = read_added_runs(read_findings_log_before(), FINDINGS_LOG.read_text(encoding="utf-8"))
    assert [text[:200] for _, _, text in runs if re.search(r"\bFHIR\b", text, re.IGNORECASE)] == []


@each_frozen_document
def test_frozen_document_keeps_every_line_it_had_before_the_rework(document):
    lost = match_lines(read_before_the_rework(document), document.read_text(encoding="utf-8"))[1]
    assert lost[:1] == [], f"first line of {document.name} no longer in place: {lost[:1]}"


@pytest.mark.parametrize(
    ("document", "markers"),
    [
        pytest.param(
            EXPERIMENT_PLAN,
            (r"\bfrozen\b", r"\bpre-?registered\b", DATE, r"\bP1-embed-followup\b", SURVEY_NAME),
            id="experiment-plan",
        ),
        pytest.param(MATRIX, (r"\bfrozen\b", r"\b2026-11-07\b", SURVEY_NAME), id="matrix"),
        pytest.param(
            CLAIM_LEDGER, (r"\bfrozen\b", r"\b2026-11-07\b", r"\b2026-11-15\b", SURVEY_NAME), id="claim-ledger"
        ),
    ],
)
def test_frozen_document_status_header_states_its_terms(document, markers):
    header = read_added_runs(read_before_the_rework(document), document.read_text(encoding="utf-8"))[0][2]
    assert missing(markers, header) == [], header


@pytest.mark.parametrize("card", list(QUESTIONS))
def test_experiment_plan_card_carries_exactly_one_status_line(card):
    lines = read_card_runs(card)
    assert len(lines) == 1, lines


@pytest.mark.parametrize(("card", "record", "summary_page"), RAN_CARDS)
def test_ran_card_status_line_names_its_record_and_summary_page(card, record, summary_page):
    lines = read_card_runs(card)
    markers = (r"\bran\b", re.escape(record), re.escape(summary_page))
    assert [missing(markers, line) for line in lines] == [[]], lines


@pytest.mark.parametrize("card", UNRUN_CARDS)
def test_unrun_card_status_line_reads_not_run(card):
    lines = read_card_runs(card)
    assert [bool(re.search(r"\bnot run\b", line, re.IGNORECASE)) for line in lines] == [True], lines


@each_rechecked_document
def test_frozen_document_ends_with_a_recheck_of_the_gap_claim_with_sources(document):
    recheck = read_added_runs(read_before_the_rework(document), document.read_text(encoding="utf-8"))[-1][2]
    assert missing((r"\bgap\b", r"\baccess", r"https?://"), recheck) == [], recheck[:300]


@each_rechecked_document
def test_recheck_section_is_dated_at_the_rework(document):
    """The re-check was made for this work, written up on or after 2026-12-05, the date of the spec."""
    recheck = read_added_runs(read_before_the_rework(document), document.read_text(encoding="utf-8"))[-1][2]
    assert max(re.findall(DATE, recheck), default="") >= "2026-12-05", recheck[:300]


@each_rechecked_document
def test_frozen_document_gains_only_a_status_header_and_a_closing_recheck(document):
    after = document.read_text(encoding="utf-8")
    runs = read_added_runs(read_before_the_rework(document), after)
    last_line = max(number for number, line in enumerate(after.splitlines()) if line.strip())
    assert (len(runs), runs[-1][1]) == (2, last_line), [text[:80] for _, _, text in runs]
