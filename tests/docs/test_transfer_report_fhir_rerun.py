"""The transfer report after the FHIR rerun (generalization spec, Addendum 2, Behaviour 62; ticket criterion 14).

No source gives the report's words. What is read is the markers the ticket names, in any case: the earlier share 18.4%, the
limit the second run raised (said in words), and that the breadcrumb result on Postman is inconclusive. The two new shares and
the counts are measured by the recorded runs and are not read; the reviewers read the rest.
"""

import re
from pathlib import Path

REPORT = Path(__file__).resolve().parents[2] / "docs" / "research" / "generalization" / "transfer-report.md"


def test_report_gives_the_earlier_share():
    assert re.search(r"18\.4\s*%", REPORT.read_text(encoding="utf-8"))


def test_report_says_the_units_limit_was_raised_for_the_second_run():
    # In words, not by the spelling of the argument: a paragraph that speaks of the units, a limit and raising it.
    paragraphs = re.split(r"\n\s*\n", REPORT.read_text(encoding="utf-8"))
    stating = [
        paragraph
        for paragraph in paragraphs
        if all(re.search(word, paragraph, re.IGNORECASE) for word in (r"unit", r"limit", r"rais"))
    ]
    assert stating != [], "no paragraph of the report says that the units limit was raised"


def test_report_says_the_breadcrumb_result_is_inconclusive():
    lines = REPORT.read_text(encoding="utf-8").splitlines()
    stating = [
        line
        for line in lines
        if re.search(r"breadcrumb", line, re.IGNORECASE) and re.search(r"inconclusive", line, re.IGNORECASE)
    ]
    assert stating != [], "no line of the report names the breadcrumb and inconclusive"
