"""The adapter guide, docs/ADAPTERS.md, is the framework a derived mapping is judged against: it covers each mapping
field, the trade-off of what to write instead, the known handling by stage, versions and quantities as strings, ISO 8601
dates, and what a repeated failure calls for.

The guide is free to choose its words. What is read is markers, in any case: each mapping field by its name in the
mapping file, each stage by its name, two values that look like numbers and are strings (`1.10`, `500m`), and the words
trade-off, ISO 8601 and validator. Whether each field's entry says what the rule picks, when that is wrong and how to
tell has no fixed marker, so it is not read.
"""

import re
from pathlib import Path

import pytest

ADAPTER_GUIDE = Path(__file__).resolve().parents[2] / "docs" / "ADAPTERS.md"

# The fields of a mapping that the guide judges, by their names in the mapping file.
MAPPING_FIELDS = [
    "unit_types",
    "primary_unit_type",
    "further_primary_unit_types",
    "views",
    "document_card",
    "render_header",
    "stub_line",
    "name_map_keys",
    "filter_keys",
    "text_keys",
    "recognition",
    "inherited_context",
    "version",
    "tools",
]


def read_guide():
    return ADAPTER_GUIDE.read_text(encoding="utf-8")


@pytest.mark.parametrize("field", MAPPING_FIELDS)
def test_adapter_guide_covers_each_mapping_field(field):
    assert re.search(rf"\b{field}\b", read_guide(), re.IGNORECASE)


@pytest.mark.parametrize(
    "stage",
    [
        pytest.param(r"\bload", id="load"),
        pytest.param(r"\brecogni[sz]e", id="recognise"),
        pytest.param(r"\bvalidat", id="validate"),
        pytest.param(r"\bfix", id="fix"),
        pytest.param(r"\btype\b", id="type"),
        pytest.param(r"\bunits\b", id="units"),
        pytest.param(r"\binherit", id="inherit"),
        pytest.param(r"\blinks\b", id="links"),
        pytest.param(r"\bcomponent schemas\b", id="component-schemas"),
    ],
)
def test_adapter_guide_lists_the_known_handling_stage(stage):
    assert re.search(stage, read_guide(), re.IGNORECASE)


def test_adapter_guide_states_trade_offs():
    assert re.search(r"\btrade-?offs?\b", read_guide(), re.IGNORECASE)


@pytest.mark.parametrize("value", ["1.10", "500m"])
def test_adapter_guide_says_versions_and_quantities_are_strings(value):
    assert value in read_guide()


def test_adapter_guide_says_iso_8601_dates_compare():
    assert re.search(r"\bISO[ -]?8601\b", read_guide(), re.IGNORECASE)


def test_adapter_guide_names_the_validator_for_repeated_failures():
    assert re.search(r"\bvalidator\b", read_guide(), re.IGNORECASE)
