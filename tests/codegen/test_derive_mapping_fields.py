"""What the mapping the derive command writes holds besides its unit types, and that codegen binds that file unedited.

The inputs are the catalog of derive_cases.py: one primary unit type, part_record, a closed key of each declared kind
(an enum, a constant, a boolean, and an enum no sample uses), a name map, an object with properties, four-word summaries
and three-word labels, strings at the root, one object deep and two objects deep, and a root constant every sample
holds. The long catalog differs only in its 40-word summaries. The file is read as the JSON the command writes, the
contract of src/jsonrag/schemas/Mapping.json, or through load_mapping. A card field or a view part is found by the key
its path names, as a whole word, so the tests depend on no card label and no path syntax.
"""

import json
import re

import pytest
from derive_cases import (
    AUTUMN,
    CATALOG,
    CATALOG_METASCHEMA,
    LONG_CATALOG,
    SPRING,
    Case,
    bind_derived,
    derive_case,
)

from jsonrag.mapping import load_mapping

PART_POINTERS = {"/parts/0", "/parts/1", "/parts/2"}

ENUM_FORMAT = Case(
    {
        "catalog.schema.json": {
            **CATALOG_METASCHEMA,
            "properties": {**CATALOG_METASCHEMA["properties"], "format": {"enum": ["parts-catalog", "parts-list"]}},
        }
    },
    "catalog.schema.json",
    {"spring.json": SPRING, "autumn.json": {**AUTUMN, "format": "parts-list"}},
)
MISSING_FORMAT = Case(
    {"catalog.schema.json": {**CATALOG_METASCHEMA, "required": ["parts"]}},
    "catalog.schema.json",
    {"spring.json": SPRING, "autumn.json": {key: value for key, value in AUTUMN.items() if key != "format"}},
)

# Where a card field may find a string, by the key its path names: the root title and the publisher's name are at most
# one object deep outside any unit; the city is two objects deep; the code is inside every unit.
STRING_PLACES = {
    "title": r"\btitle\b",
    "publisher name": r"\bpublisher\b.*\bname\b",
    "address city": r"\bcity\b",
    "part code": r"\bcode\b",
}


def read_written(output):
    """The mapping file as the JSON the command wrote."""
    return json.loads(output.read_text(encoding="utf-8"))


def list_card_fields(output):
    return read_written(output)["document_card"]["fields"]


def join_paths(field):
    """Every path a card field reads, as one text."""
    return " ".join([field.get("path", ""), *field.get("paths", [])])


@pytest.fixture
def catalog_output(project, no_hosted_endpoint):
    """The mapping derived from the catalog's two samples."""
    return derive_case(project, CATALOG)


@pytest.fixture
def long_catalog_output(project, no_hosted_endpoint):
    """The mapping derived from the long catalog's two samples."""
    return derive_case(project, LONG_CATALOG)


@pytest.fixture
def catalog_class(project, import_file, catalog_output):
    """The class codegen writes for the catalog metaschema and the derived file, named in a manifest as written."""
    return bind_derived(project, import_file, CATALOG, catalog_output)


@pytest.fixture
def spring(catalog_class):
    return catalog_class(json.dumps(SPRING))


@pytest.mark.parametrize(
    ("key", "is_filter"),
    [
        pytest.param("kind", True, id="enum"),
        pytest.param("grade", True, id="constant"),
        pytest.param("spare", True, id="boolean"),
        pytest.param("finish", True, id="closed-key-absent-from-every-sample"),
        pytest.param("code", False, id="plain-string"),
        pytest.param("label", False, id="string-with-few-sampled-values"),
    ],
)
def test_closed_filters_are_what_the_metaschema_declares_closed(catalog_output, key, is_filter):
    assert (key in load_mapping(catalog_output).filter_keys) == is_filter


@pytest.mark.parametrize(
    ("key", "is_name_map"),
    [
        pytest.param("attributes", True, id="values-declared-no-names"),
        pytest.param("dimensions", False, id="object-with-properties-in-a-unit"),
        pytest.param("publisher", False, id="object-with-properties-at-the-root"),
    ],
)
def test_name_maps_are_objects_declaring_values_and_no_names(catalog_output, key, is_name_map):
    assert (key in load_mapping(catalog_output).name_map_keys) == is_name_map


@pytest.mark.parametrize(
    ("key", "is_prose"),
    [
        pytest.param("summary", True, id="median-4-words"),
        pytest.param("label", False, id="median-3-words"),
    ],
)
def test_prose_is_a_string_with_a_median_of_at_least_four_words(catalog_output, key, is_prose):
    assert (key in load_mapping(catalog_output).text_keys) == is_prose


def test_units_under_20_words_of_prose_get_one_short_view(catalog_output):
    assert len(read_written(catalog_output)["views"]) == 1


def test_units_with_20_or_more_words_of_prose_get_three_views(long_catalog_output):
    views = read_written(long_catalog_output)["views"].values()
    # The name; the name and the prose; the unit as minified JSON. Sorted, because the order of the views is free.
    assert sorted(tuple(part["kind"] for part in view) for view in views) == [
        ("display_name",),
        ("display_name", "values"),
        ("json",),
    ]


def test_name_and_prose_view_shows_the_prose_key(long_catalog_output):
    views = read_written(long_catalog_output)["views"].values()
    paths = [part["path"] for view in views for part in view if part["kind"] == "values"]
    assert [bool(re.search(r"\bsummary\b", path)) for path in paths] == [True]


def test_card_counts_the_units_of_each_primary_type(catalog_output):
    assert [field["unit_type"] for field in list_card_fields(catalog_output) if field["kind"] == "count"] == [
        "part_record"
    ]


def test_card_tallies_a_closed_filter_of_the_units(catalog_output):
    tallies = [
        field["unit_type"]
        for field in list_card_fields(catalog_output)
        if field["kind"] == "tally" and re.search(r"\bkind\b", field["path"])
    ]
    assert tallies == ["part_record"]


def test_card_holds_strings_at_most_one_object_deep_outside_units(catalog_output):
    paths = [join_paths(field) for field in list_card_fields(catalog_output) if field["kind"] != "tally"]
    found = {place: any(re.search(pattern, path) for path in paths) for place, pattern in STRING_PLACES.items()}
    assert found == {"title": True, "publisher name": True, "address city": False, "part code": False}


def test_render_header_is_the_display_name(catalog_output):
    assert [part["kind"] for part in read_written(catalog_output)["render_header"]] == ["display_name"]


def test_stub_line_is_the_short_view_without_a_prose_view(catalog_output):
    written = read_written(catalog_output)
    assert [written["stub_line"]] == list(written["views"].values())


def test_stub_line_is_the_name_with_the_first_20_words_of_prose(long_catalog_output):
    stub = read_written(long_catalog_output)["stub_line"]
    assert [(part["kind"], part.get("words")) for part in stub] == [("display_name", None), ("values", 20)]


def test_root_constant_in_every_sample_recognises_documents(catalog_output):
    recognition = load_mapping(catalog_output).recognition
    assert (
        bool(re.search(r"\bformat\b", recognition.path)),
        bool(re.fullmatch(recognition.pattern, "parts-catalog")),
    ) == (True, True)


@pytest.mark.parametrize(
    ("value", "is_recognised"),
    [
        pytest.param("parts-catalog", True, id="first-value"),
        pytest.param("parts-list", True, id="second-value"),
        pytest.param("parts-index", False, id="value-outside-the-enum"),
    ],
)
def test_root_enum_in_every_sample_recognises_each_value(project, no_hosted_endpoint, value, is_recognised):
    recognition = load_mapping(derive_case(project, ENUM_FORMAT)).recognition
    assert bool(re.fullmatch(recognition.pattern, value)) == is_recognised


def test_root_constant_missing_from_a_sample_gives_no_recognition(project, no_hosted_endpoint):
    assert load_mapping(derive_case(project, MISSING_FORMAT)).recognition is None


def test_mapping_holds_no_inherited_context(catalog_output):
    assert load_mapping(catalog_output).inherited_context == ()


def test_mapping_holds_no_version_check(catalog_output):
    assert load_mapping(catalog_output).version is None


def test_mapping_holds_no_links(catalog_output):
    assert bool(read_written(catalog_output).get("links")) is False


def test_codegen_binds_the_derived_mapping_unedited(catalog_class):
    # Both samples build, and each ranks its three parts (the ranked-list shape: no whole document, no rest unit).
    assert [
        len(
            catalog_class(json.dumps(sample), whole_document=False, rest_unit=False, result_cap=10)
            .retrieve("steel bolt")
            .results
        )
        for sample in (SPRING, AUTUMN)
    ] == [
        3,
        3,
    ]


def test_derived_class_retrieve_ranks_every_unit(catalog_class):
    ranked = catalog_class(json.dumps(SPRING), whole_document=False, rest_unit=False, result_cap=10)
    assert {result.pointers[0] for result in ranked.retrieve("steel bolt").results} == PART_POINTERS


def test_derived_class_search_finds_the_unit_holding_the_keyword(spring):
    assert [hit.pointer for hit in spring.search("Brass")] == ["/parts/1"]


def test_derived_class_get_returns_the_unit(spring):
    assert spring.get("/parts/2").value == SPRING["parts"][2]
