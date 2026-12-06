"""The transfer report, docs/research/generalization/transfer-report.md, lists Postman among the formats derive was tuned
on.

Epic #156 (spec fhir-transfer, Behaviour 33): "The transfer report's statement that Postman was not tuned on is corrected: Postman is
one of the seven formats derive was tuned on." The report is free to choose its words. What is read is markers, in any
case, inside one paragraph: Postman, derive, and tuned (or tuning). Whether the paragraph also negates the claim has no
marker the spec names and is not read.
"""

import re
from pathlib import Path

REPORT = Path(__file__).resolve().parents[2] / "docs" / "research" / "generalization" / "transfer-report.md"


def test_report_names_postman_beside_the_formats_derive_was_tuned_on():
    paragraphs = re.split(r"\n\s*\n", REPORT.read_text(encoding="utf-8"))
    stating = [
        paragraph
        for paragraph in paragraphs
        if all(
            re.search(word, paragraph, re.IGNORECASE) for word in (r"\bpostman\b", r"\bderive\b", r"\btun(ed|ing)\b")
        )
    ]
    assert stating != [], "no paragraph of the report names Postman, derive and tuning together"
