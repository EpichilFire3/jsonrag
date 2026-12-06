"""The adapter guide, docs/ADAPTERS.md, records the licence of the HL7 FHIR R4 JSON schema where it records the other
downloaded metaschemas and their licences.

The guide is free to choose its words, so only markers are read, in any case: the metaschema's name and version, and a
licence, in one paragraph (a table is one paragraph). Which licence it is has no source in the spec, so it is not read.
"""

import re
from pathlib import Path

ADAPTER_GUIDE = Path(__file__).resolve().parents[2] / "docs" / "ADAPTERS.md"
PARAGRAPH = re.compile(r"\S.*?(?=\n[ \t]*\n|\Z)", re.DOTALL)


def test_adapter_guide_records_the_licence_of_the_fhir_r4_metaschema():
    paragraphs = PARAGRAPH.findall(ADAPTER_GUIDE.read_text(encoding="utf-8"))
    assert any(
        re.search(r"\bfhir r4\b", paragraph, re.IGNORECASE) and re.search(r"\blicen[cs]e", paragraph, re.IGNORECASE)
        for paragraph in paragraphs
    ), "no paragraph of the guide names FHIR R4 beside a licence"
