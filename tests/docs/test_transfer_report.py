"""The transfer report, docs/research/generalization/transfer-report.md: pass or fail for each format, one line each,
the mapping fields that needed hand edits, and for each OpenAPI finding whether it held, did not, or was not tested
(generalization spec, Behaviour 29 to 33 and Addendum 1 requirements 47 and 49; ticket criteria 1, 4 and 6, and the
Demo: "five formats, one line each, and the list of findings").

No source gives the report's words. What is read is the markers the ticket and the spec name, in any case: the five
formats (Postman, FHIR, SBOM or CycloneDX, SARIF, CRDs; ledger ruling), the verdict words pass and fail, the finding
verdicts the ticket quotes (held, did not, not tested), the three re-tested findings by their subject (hybrid,
breadcrumb, views), hand edits, recall@10, the 2,931 questions and component schemas. The numbers the report gives are
measured by the real-data runs and are not read.
"""

import re
from pathlib import Path

import pytest

REPORT = Path(__file__).resolve().parents[2] / "docs" / "research" / "generalization" / "transfer-report.md"
FORMAT_VERDICT = r"\b(pass|passes|passed|fail|fails|failed)\b"
# The computed-answer formats of requirement 30 are #139's: the dispatch authority of this ticket (ledger, Round 1)
# quotes "cite its results when they exist at your final head, and say "not available at this head" otherwise".
CITED_VERDICT = r"\b(pass|passes|passed|fail|fails|failed)\b|\bnot available at this head\b"
FINDING_VERDICT = r"\b(held|did not|not tested)\b"


def read_report():
    return REPORT.read_text(encoding="utf-8")


def lines_naming(pattern):
    """The report's lines that match the pattern, in any case."""
    return [line for line in read_report().splitlines() if re.search(pattern, line, re.IGNORECASE)]


@pytest.mark.parametrize(
    ("name", "verdict"),
    [
        pytest.param(r"\bpostman\b", FORMAT_VERDICT, id="postman"),
        pytest.param(r"\bfhir\b", FORMAT_VERDICT, id="fhir"),
        pytest.param(r"\b(sbom|cyclonedx)\b", CITED_VERDICT, id="sbom"),
        pytest.param(r"\bsarif\b", CITED_VERDICT, id="sarif"),
        pytest.param(r"\bcrds?\b", CITED_VERDICT, id="crds"),
    ],
)
def test_report_states_pass_or_fail_on_the_line_of_each_format(name, verdict):
    verdicts = [line for line in lines_naming(name) if re.search(verdict, line, re.IGNORECASE)]
    assert verdicts != [], f"no line names {name} with {verdict}"


@pytest.mark.parametrize(
    "finding",
    [
        pytest.param(r"\bhybrid\b", id="hybrid-against-dense"),
        pytest.param(r"\bbreadcrumbs?\b", id="breadcrumb-against-none"),
        pytest.param(r"\bviews?\b", id="view-numbers"),
    ],
)
def test_report_states_whether_each_retested_finding_held(finding):
    verdicts = [line for line in lines_naming(finding) if re.search(FINDING_VERDICT, line, re.IGNORECASE)]
    assert verdicts != [], f"no line names {finding} with held, did not or not tested"


def test_report_lists_the_hand_edits():
    assert re.search(r"\bhand[- ]edit", read_report(), re.IGNORECASE)


def test_report_gives_recall_at_10():
    assert re.search(r"recall@10", read_report(), re.IGNORECASE)


def test_report_gives_the_fhir_share_of_the_2931_questions():
    assert re.search(r"\b2,?931\b", read_report())


def test_report_states_the_component_schema_case():
    assert re.search(r"\bcomponent schemas?\b", read_report(), re.IGNORECASE)
