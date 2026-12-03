"""The adapter guide states, under the primary unit types, the case where component schemas hold the best score
(generalization spec, Addendum 1, requirement 47): "The adapter guide states it under the primary unit types, as a case
where the rule is wrong, with how to tell and the alternative." The measured count is "13 of 24 single OpenAPI 3.0
specs".

No source gives the guide's sentences, so only markers are read, in any case: the words component schemas, the count
13 of 24, OpenAPI 3.0, wrong, how to tell and the alternative. They are read inside the guide's section on the primary
unit types: every section whose heading names the primary unit type or types, up to the next heading of the same level
or a higher one.
"""

import re
from pathlib import Path

ADAPTER_GUIDE = Path(__file__).resolve().parents[2] / "docs" / "ADAPTERS.md"
HEADING = re.compile(r"^(#+)\s+(.*)$")
PRIMARY_UNIT_TYPES = re.compile(r"primary[ _]unit[ _]types?", re.IGNORECASE)


def read_primary_unit_type_sections():
    """The text of every section of the guide whose heading names the primary unit types."""
    sections = []
    current = None
    level = 0
    for line in ADAPTER_GUIDE.read_text(encoding="utf-8").splitlines():
        heading = HEADING.match(line)
        if heading and current is not None and len(heading.group(1)) <= level:
            sections.append("\n".join(current))
            current = None
        if heading and current is None and PRIMARY_UNIT_TYPES.search(heading.group(2)):
            current = []
            level = len(heading.group(1))
        if current is not None:
            current.append(line)
    if current is not None:
        sections.append("\n".join(current))
    return "\n\n".join(sections)


def test_primary_unit_types_section_names_component_schemas():
    assert re.search(r"\bcomponent[ -]schemas?\b", read_primary_unit_type_sections(), re.IGNORECASE)


def test_primary_unit_types_section_gives_the_measured_count_13_of_24():
    assert re.search(r"\b13\s+of\s+(?:the\s+)?24\b", read_primary_unit_type_sections(), re.IGNORECASE)


def test_primary_unit_types_section_says_the_count_is_of_openapi_3_0_specs():
    assert re.search(r"\bOpenAPI\s+3\.0\b", read_primary_unit_type_sections(), re.IGNORECASE)


def test_primary_unit_types_section_gives_component_schemas_as_a_case_where_the_rule_is_wrong():
    assert re.search(r"\bwrong\b", read_primary_unit_type_sections(), re.IGNORECASE)


def test_primary_unit_types_section_says_how_to_tell():
    assert re.search(r"\bhow\s+to\s+tell\b", read_primary_unit_type_sections(), re.IGNORECASE)


def test_primary_unit_types_section_gives_the_alternative():
    assert re.search(r"\b(?:alternative|instead)\b", read_primary_unit_type_sections(), re.IGNORECASE)
