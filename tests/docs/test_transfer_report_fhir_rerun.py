"""The transfer report after the FHIR rerun (generalization spec, Addendum 2, Behaviour 62; ticket criterion 14).

No source gives the report's words. What is read is the markers the ticket names, in any case: the earlier share 18.4%, the
limit the second run raised (`max_units`), and that the breadcrumb result on Postman is inconclusive. The two new shares and
the counts are measured by the recorded runs and are not read; the reviewers read the rest.
"""

import re
from pathlib import Path

import pytest

REPORT = Path(__file__).resolve().parents[2] / "docs" / "research" / "generalization" / "transfer-report.md"


@pytest.mark.parametrize(
    "marker", [pytest.param(r"18\.4\s*%", id="earlier-share"), pytest.param(r"max_units", id="raised-limit")]
)
def test_report_gives_the_earlier_share_and_the_limit_of_the_second_run(marker):
    assert re.search(marker, REPORT.read_text(encoding="utf-8"))


def test_report_says_the_breadcrumb_result_is_inconclusive():
    lines = REPORT.read_text(encoding="utf-8").splitlines()
    stating = [
        line
        for line in lines
        if re.search(r"breadcrumb", line, re.IGNORECASE) and re.search(r"inconclusive", line, re.IGNORECASE)
    ]
    assert stating != [], "no line of the report names the breadcrumb and inconclusive"
