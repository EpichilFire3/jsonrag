"""What the project says of itself to a reader who has not seen it: the top of CLAUDE.md, docs/ARCHITECTURE.md with the
docstrings and the package description that repeat it, the adapter guide's account of derived mappings, the CRD unit
experiment in the transfer report and the findings log, the size of a saved file in the two documents that give it, the
clinical term that left the place reader, and the worked example of the process.

A phrase is read whole only where ticket #199 quotes it as one to remove. Everything else is read by the names and
figures the ticket gives, in any case.
"""

import re
import tomllib

import pytest
from page_text import find_paragraphs
from test_repository_licences import ROOT, collapse

PASSED_STATES = r"\bOpenAPI first\b|\bthe one adapter\b|\buntil the P1 verdict\b"


def read_document(name):
    return (ROOT / name).read_text(encoding="utf-8")


def read_descriptions():
    """The architecture document, each module of the library and the package description, by name."""
    modules = sorted((ROOT / "src" / "jsonrag").rglob("*.py"))
    texts = {str(path.relative_to(ROOT)): path.read_text(encoding="utf-8") for path in modules}
    texts["docs/ARCHITECTURE.md"] = read_document("docs/ARCHITECTURE.md")
    texts["pyproject.toml description"] = tomllib.loads(read_document("pyproject.toml"))["project"]["description"]
    return {name: collapse(text) for name, text in texts.items()}


@pytest.mark.parametrize(
    "marker",
    [
        pytest.param(r"\bagents\b", id="for-the-coding-agents"),
        pytest.param(r"\bepf3\b", id="names-the-epf3-skills"),
        pytest.param(r"\bnot public\b", id="the-skills-are-not-public"),
        pytest.param(r"\bjsonrag\b.*\bnot\b.*\bneed|\bnot\b.*\bneed.*\bjsonrag\b", id="jsonrag-does-not-need-them"),
    ],
)
def test_agent_instructions_open_by_saying_who_they_are_for(marker):
    opening = re.split(r"^- ", read_document("CLAUDE.md"), maxsplit=1, flags=re.MULTILINE)[0]
    assert re.search(marker, collapse(opening), re.IGNORECASE)


def test_no_description_of_the_library_names_a_state_that_has_passed():
    found = {name: re.findall(PASSED_STATES, text, re.IGNORECASE) for name, text in read_descriptions().items()}
    assert {name: phrases for name, phrases in found.items() if phrases} == {}


def test_architecture_document_opens_with_a_paragraph_on_jsonrag():
    """The first block under the title is prose that names jsonrag, not a heading, a list or a table."""
    parts = re.split(r"\n[ \t]*\n", read_document("docs/ARCHITECTURE.md"))
    blocks = [re.sub(r"\A(?:#{1,6}[^\n]*\n?)+", "", part.strip()).strip() for part in parts]
    first = next(block for block in blocks if block)
    assert re.match(r"[-*+] |\d+\. |\||```|~~~", first) is None
    assert re.search(r"\bjsonrag\b", collapse(first), re.IGNORECASE)


def test_adapter_guide_gives_the_fhir_build_times_with_their_commit():
    """The second time is read as 8, its unit "s" being written or carried over from the first."""
    markers = (r"\b34 s", r"\b146\b", r"(?<![\d.])8\b", r"\bcompartment", r"\b0851357")
    assert find_paragraphs(read_document("docs/ADAPTERS.md"), *markers) != []


def test_adapter_guide_says_a_mapping_is_derived_by_rules_not_by_a_model():
    """Rules write the mapping and a model does not: one paragraph holds mapping, rules, model and a refusal."""
    refusal = r"\b(?:not|never|no|without|instead of|rather than)\b"
    markers = (r"\bmapping", r"\brules?\b", r"\b(?:language )?model\b", refusal)
    assert find_paragraphs(read_document("docs/ADAPTERS.md"), *markers) != []


@pytest.mark.parametrize("document", ["docs/research/generalization/transfer-report.md", "docs/FINDINGS.md"])
def test_crd_unit_experiment_says_its_questions_came_from_field_descriptions(document):
    descriptions = r"\bfields?\b[^.]{0,40}\bdescriptions?\b|\bdescriptions?\b[^.]{0,40}\bfields?\b"
    assert find_paragraphs(read_document(document), r"\bquestions?\b", r"\b(?:written|wrote)\b", descriptions) != []


def test_local_embedder_source_points_at_the_core_defaults_page():
    assert "docs/experiments/core-defaults.md" in read_document("src/jsonrag/local_embedder.py")


@pytest.mark.parametrize("name", ["src/jsonrag/places.py", "NOTICE"])
def test_clinical_term_is_gone_from_the_place_reader_and_the_notice(name):
    assert "mitral stenosis" not in collapse(read_document(name)).lower()


def test_usage_and_core_benchmark_give_the_saved_file_size_in_one_unit():
    """The sizes read are those in megabytes, decimal or binary, in a paragraph or table that speaks of saving."""
    saving = {
        name: " ".join(find_paragraphs(read_document(name), r"\bsav(?:e|es|ed|ing)\b"))
        for name in ("docs/USAGE.md", "docs/research/jsonrag/core-benchmark.md")
    }
    units = {name: set(re.findall(r"\d\s?(MB|MiB)\b", text)) for name, text in saving.items()}
    assert [name for name, found in units.items() if not found] == []
    assert len(set.union(*units.values())) == 1, units


def test_process_example_names_its_first_and_last_issue():
    named = set(re.findall(r"(?:#|issues/)(\d+)\b", read_document("docs/process-example.md")))
    assert {"91", "95"} - named == set()
