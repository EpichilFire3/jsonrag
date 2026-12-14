"""What a first reader of README.md needs: an example ahead of the results, where its input comes from, what the first
build costs, and what the results are and are not.

The figures are those ticket #199 gives for the final comparison. The README is free to choose its words, so what is
read is the figures and names, in any case, and where two must stand together, that one paragraph holds both. The words
of the body are those outside fenced code, without the addresses of links.
"""

import re

import pytest
from documentation_files import README, blank_code_blocks, read_link_targets
from page_text import find_paragraphs, read_code_blocks
from test_readme import read_heading_section, read_tables

SITE = "https://epichilfire3.github.io/jsonrag/"
DURATION = r"\b(?:\d+|an?|one|two|three|four|five|ten|few)\s*(?:s|sec|seconds?|min|minutes?)\b"


def read_readme():
    return README.read_text(encoding="utf-8")


def test_readme_shows_an_example_before_its_first_table_of_figures():
    text = read_readme()
    example = re.search(r"^[ \t]*(?:```|~~~)", text, re.MULTILINE)
    results = [table for table in read_tables(text) if re.search(r"\d\.\d", table)]
    assert (example is not None, results != []) == (True, True)
    assert example.start() < blank_code_blocks(text).index(results[0])


def test_readme_gives_a_command_that_downloads_stripe_json():
    blocks = [code for _, code in read_code_blocks(read_readme())]
    assert [code for code in blocks if "stripe.json" in code and re.search(r"https?://\S+", code)] != []


def test_readme_says_the_first_build_downloads_the_model():
    assert find_paragraphs(read_readme(), r"\bfirst\b", r"\bbuild", r"\bdownload", r"\bmodel\b") != []


def test_readme_says_how_long_a_build_takes():
    assert find_paragraphs(read_readme(), r"\bbuild", DURATION) != []


def test_readme_links_to_the_site_in_its_first_quarter():
    text = read_readme()
    assert SITE in text[: len(text) // 4]


def test_readme_body_is_at_most_1500_words():
    body = re.sub(r"\]\([^)]*\)", "]", blank_code_blocks(read_readme()))
    assert len([word for word in body.split() if re.search(r"\w", word)]) <= 1500


def test_readme_says_the_results_are_the_script_grade_averaged_over_two_models():
    """The two models are counted ("two models", "both models") or both named: the two answering models, DeepSeek
    and gpt-oss."""
    markers = (r"\bscript\b", r"\bgrade", r"\b(?:mean|averaged?)\b")
    counted = r"\b(?:two|both) models\b"
    named = (r"\bDeepSeek\b", r"\bgpt-oss\b")
    found = [
        paragraph
        for paragraph in find_paragraphs(read_readme(), *markers)
        if re.search(counted, paragraph, re.IGNORECASE)
        or all(re.search(name, paragraph, re.IGNORECASE) for name in named)
    ]
    assert found != []


def test_readme_says_the_higher_figures_are_the_judge_models_grade():
    assert find_paragraphs(read_readme(), r"\b68\.1\b", r"\b57\.9\b", r"\bjudge\b") != []


@pytest.mark.parametrize(
    "markers",
    [
        pytest.param(
            (r"\bFHIR\b", r"\b(?:2|two) (?:to|or) (?:3|three) (?:points\b|on FHIR\b)"), id="fhir-lead-of-2-to-3-points"
        ),
        pytest.param((r"\b198\b", r"\b365\b"), id="198-of-365-questions-reused"),
        pytest.param((r"\b167\b", r"\b10\.5\b", r"\b1\.5\b"), id="the-167-new-questions"),
        pytest.param((r"\b14\.2\b", r"\b6\.0\b"), id="gain-per-model"),
        pytest.param((r"\btokens\b", r"\b(?:two|2) to (?:three|3) times\b"), id="tokens-on-five-formats"),
        pytest.param((r"\btokens\b", r"\bFHIR\b", r"\b(?:ten|10) times\b"), id="tokens-on-fhir"),
    ],
)
def test_readme_states_each_limit_of_the_final_comparison(markers):
    assert find_paragraphs(read_readme(), *markers) != []


def test_readme_says_geojson_was_read_through_a_mapping_derived_from_its_schema():
    assert find_paragraphs(read_readme(), r"\bGeoJSON\b", r"\bmapping\b", r"\bderived\b", r"\bschema\b") != []


def test_readme_gives_the_jq_agents_tie_and_says_what_that_agent_is():
    # The owner's ruling of 2026-12-14: the README may name the comparator, with a note that it works in a terminal.
    text = read_readme()
    tie = find_paragraphs(text, r"\bjq\b", r"\bties\b", r"67\.5%", r"68\.1%")
    note = find_paragraphs(text, r"\bjq\b", r"\bterminal\b", r"\bnot part of jsonrag\b")
    assert (tie != [], note != []) == (True, True)


def test_how_this_was_built_links_to_the_process_example():
    section = read_heading_section(read_readme(), "How this was built")
    assert "docs/process-example.md" in read_link_targets(section)
