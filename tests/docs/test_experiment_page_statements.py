"""What the experiment summary pages under docs/experiments say about how a result came about: the question of the final
comparison, its pilot run, the ruling behind the hybrid preset, the choice of the core defaults, and which harnesses
are records only.

The pages are free to choose their words. What is read is the figures and names ticket #199 gives, in any case; a
phrase is read whole only where the ticket quotes it as one to remove. That each page has its parts and links to its
record is tests/docs/test_experiment_summary_pages.py's.
"""

import re

import pytest
from page_text import find_paragraphs
from test_readme import read_heading_section
from test_repository_licences import ROOT, collapse

PAGES = ROOT / "docs" / "experiments"
COMPARING_PAGES = (
    "docs/experiments/final-comparison.md",
    "docs/experiments/README.md",
    "site/index.html",
    "site/app.js",
    "site/figures.json",
)
OLD_QUESTIONS = r"what you would build yourself|the pipelines a user would build"


def read_page(name):
    return (PAGES / name).read_text(encoding="utf-8")


def read_pilot_section():
    return read_heading_section(read_page("final-comparison.md"), "Pilot run")


@pytest.mark.parametrize("path", COMPARING_PAGES)
def test_no_page_compares_jsonrag_with_what_a_user_would_build(path):
    text = collapse((ROOT / path).read_text(encoding="utf-8"))
    assert re.findall(OLD_QUESTIONS, text, re.IGNORECASE) == []


@pytest.mark.parametrize("page", ["final-comparison.md", "README.md"])
def test_page_names_a_standard_pipeline_tuned_the_same_way(page):
    markers = (r"\bstandard\b", r"\bpipeline", r"\btuned\b", r"\bsame\b")
    assert find_paragraphs(read_page(page), *markers) != []


def test_embedding_screen_page_names_each_set_whose_mrr_order_changed():
    """The two sets are W-REST, the Spotify and TMDB documents, and W-GURU. A page that explains a set in place of its
    code names its documents."""
    markers = (r"\bMRR\b", r"\border", r"\bW-REST\b|\bSpotify\b", r"guru\b")
    assert find_paragraphs(read_page("p0-embed-screen.md"), *markers) != []


@pytest.mark.parametrize(
    "marker",
    [
        pytest.param(r"issues/181\b", id="link-to-issue-181"),
        pytest.param(r"\b856\b", id="856-answers-carried-over"),
        pytest.param(r"\b167\b", id="167-new-questions"),
        pytest.param(r"\btuned\b", id="only-one-side-was-tuned"),
        pytest.param(r"\bcount", id="counting-tool-left-out"),
        pytest.param(r"\bOpenAPI\b", id="whole-objects-asked-for-on-openapi"),
        pytest.param(r"\b(?:10|ten) results\b", id="context-stopped-at-10-results"),
        pytest.param(r"\bFHIR\b", id="fhir-added"),
    ],
)
def test_pilot_run_section_states_each_reason_for_the_redesign(marker):
    assert re.search(marker, read_pilot_section(), re.IGNORECASE)


def test_pilot_run_section_gives_no_score():
    section = read_pilot_section()
    assert section != "", "no heading Pilot run"
    assert re.findall(r"\d\s*%|\b\d[\d.]* (?:percent|points?)\b", section) == []


def test_agent_page_says_the_gate_2_ruling_set_the_hybrid_preset():
    markers = (r"\bhybrid\b", r"\bGate 2\b", r"\bpre-?registered\b")
    assert find_paragraphs(read_page("p3-agent.md"), *markers) != []


def test_experiments_index_links_the_glossary():
    assert re.search(r"\]\(\.\./CONTEXT\.md[)#]", read_page("README.md"))


def test_experiments_index_says_the_early_harnesses_hold_machine_paths():
    markers = (r"\bphases? 0\b", r"\bharness", r"\bpaths?\b")
    assert find_paragraphs(read_page("README.md"), *markers) != []


def test_experiments_index_links_the_core_defaults_page():
    assert re.search(r"\]\((?:\./)?core-defaults\.md[)#]", read_page("README.md"))


@pytest.mark.parametrize(
    "markers",
    [
        pytest.param((r"\bbge-base\b", r"\b10\b", r"\b15 minutes\b"), id="build-time-cap-raised-from-10-to-15-minutes"),
        pytest.param((r"\bhybrid\b", r"\b0\.75\b"), id="weight-of-the-meaning-based-half"),
        pytest.param((r"\bhybrid\b", r"\bequal\b", r"\bguards?\b"), id="equal-weights-failed-the-guards"),
    ],
)
def test_core_defaults_page_states_each_decision(markers):
    assert find_paragraphs(read_page("core-defaults.md"), *markers) != []
