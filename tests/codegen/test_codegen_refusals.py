"""What stops codegen, what the error names, and that nothing is written when it stops.

Every refused manifest lists a valid entry before the broken one, so codegen that writes as it reads leaves a file
behind. What an error names matters and its wording does not, so a message is searched for the entry and for the
failing part, by name, by location or as the failing text itself.
"""

import re
import subprocess
import sys

import pytest

from jsonrag.codegen import CodegenError, write_retrievers

BUNDLED_IDS = (
    "http://swagger.io/v2/schema.json",
    "https://spec.openapis.org/oas/3.0/schema/2024-10-18",
    "https://spec.openapis.org/oas/3.1/schema-base/2025-11-23",
)
BROKEN = "BrokenRetriever"
# The broken entry, by its class or by its place in the manifest.
NAMES_THE_BROKEN_ENTRY = r"BrokenRetriever|entries\W*1\b|[Ee]ntry\W*[12]\b|line \d+"
UNPARSABLE_PATH = "$.broken["
BROKEN_METASCHEMA = "broken.schema.json"
DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
DRAFT_07 = "http://json-schema.org/draft-07/schema#"
DRAFT_04 = "http://json-schema.org/draft-04/schema#"
DRAFT_03 = "http://json-schema.org/draft-03/schema#"
DRAFT_03_WITHOUT_FRAGMENT = "http://json-schema.org/draft-03/schema"
# The dialect, by its address or in words.
NAMES_DRAFT_3 = r"[Dd]raft[ -]?0?3\b"

UNUSABLE_ADAPTERS = """
class NotAnAdapter:
    pass


def build_adapter(mapping):
    return mapping
"""


def read_refusal(manifest):
    """The message of the error codegen stops with."""
    with pytest.raises(CodegenError) as refusal:
        write_retrievers(manifest)
    return str(refusal.value)


def list_with_broken_mapping(project, mapping):
    """A manifest whose second entry names this mapping."""
    project.write("broken.mapping.json", mapping)
    return project.list_entries({}, {"class": BROKEN, "mapping": "broken.mapping.json"})


def list_with_broken_metaschema(project, metaschema):
    """A manifest whose second entry names a local file with this metaschema."""
    project.write(BROKEN_METASCHEMA, metaschema)
    return project.list_entries({}, {"class": BROKEN, "metaschema": BROKEN_METASCHEMA})


def write_nested_metaschema(project, depth, name="deep.schema.json"):
    """Write a valid metaschema whose objects are nested this deep. It is written as text, because json.dumps has a
    recursion limit of its own."""
    opening = f'{{"$schema": "{DRAFT_2020_12}", "not": ' + '{"not": ' * (depth - 2)
    project.write_text(name, opening + "{}" + "}" * (depth - 1))


def replace_at(mapping, location, value):
    """Put value at a location of the mapping, given as the keys and indexes that lead to it."""
    *parents, last = location
    target = mapping
    for key in parents:
        target = target[key]
    target[last] = value


@pytest.mark.parametrize(
    "metaschema",
    [
        pytest.param("urn:example:unknown-metaschema", id="unknown-id"),
        pytest.param("absent.schema.json", id="absent-file"),
        pytest.param(".", id="directory"),
    ],
)
def test_unknown_metaschema_is_refused_listing_the_bundled_ids(project, metaschema):
    manifest = project.list_entries({}, {"class": BROKEN, "metaschema": metaschema})
    before = project.read_files()
    message = read_refusal(manifest)
    assert [bundled for bundled in BUNDLED_IDS if bundled not in message] == []
    assert project.read_files() == before


def test_unknown_metaschema_url_is_refused_without_the_network(project, no_hosted_endpoint):
    manifest = project.list_entries({}, {"class": BROKEN, "metaschema": "http://127.0.0.1:9/schema.json"})
    assert BUNDLED_IDS[0] in read_refusal(manifest)


def test_metaschema_path_with_a_null_byte_is_refused_listing_the_bundled_ids(project):
    manifest = project.list_entries({}, {"class": BROKEN, "metaschema": "kitchen\0.schema.json"})
    before = project.read_files()
    message = read_refusal(manifest)
    assert [bundled for bundled in BUNDLED_IDS if bundled not in message] == []
    assert project.read_files() == before


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b'{"type": ', id="cut-short"),
        pytest.param(b'{"title": "\xff"}', id="not-utf-8"),
    ],
)
def test_local_metaschema_that_does_not_parse_is_refused_naming_the_file(project, content):
    (project.root / BROKEN_METASCHEMA).write_bytes(content)
    manifest = project.list_entries({}, {"class": BROKEN, "metaschema": BROKEN_METASCHEMA})
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert BROKEN_METASCHEMA in message
    assert project.read_files() == before


def test_local_metaschema_that_does_not_parse_is_refused_naming_the_line(project):
    project.write_text(BROKEN_METASCHEMA, '{\n  "type": "object"\n  "required": []\n}\n')
    manifest = project.list_entries({}, {"class": BROKEN, "metaschema": BROKEN_METASCHEMA})
    assert "line 3" in read_refusal(manifest)


@pytest.mark.parametrize(
    ("metaschema", "failing_part"),
    [
        pytest.param(
            {"$schema": DRAFT_2020_12, "properties": {"shelf": {"type": "strnig"}}}, "shelf|strnig", id="draft-2020-12"
        ),
        # A number here is valid in draft 2020-12 and not in draft 4, where exclusiveMinimum is a boolean.
        pytest.param({"$schema": DRAFT_04, "minimum": 1, "exclusiveMinimum": 5}, "exclusiveMinimum", id="draft-4"),
    ],
)
def test_local_metaschema_invalid_under_the_dialect_it_declares_is_refused(project, metaschema, failing_part):
    manifest = list_with_broken_metaschema(project, metaschema)
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert BROKEN_METASCHEMA in message
    assert re.search(failing_part, message), message
    assert project.read_files() == before


@pytest.mark.parametrize(
    "dialect",
    [
        pytest.param(DRAFT_03, id="empty-fragment"),
        pytest.param(DRAFT_03_WITHOUT_FRAGMENT, id="no-fragment"),
    ],
)
def test_local_metaschema_that_declares_draft_3_is_refused_naming_the_dialect(project, dialect):
    metaschema = {"$schema": dialect, "properties": {"shelf": {"type": "string"}}}
    manifest = list_with_broken_metaschema(project, metaschema)
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert BROKEN_METASCHEMA in message
    assert re.search(NAMES_DRAFT_3, message), message
    assert project.read_files() == before


@pytest.mark.parametrize(
    ("dialect", "reference"),
    [
        pytest.param(DRAFT_03, "shapes.schema.json", id="empty-fragment"),
        pytest.param(DRAFT_03_WITHOUT_FRAGMENT, "shapes.schema.json", id="no-fragment"),
        pytest.param(DRAFT_03, "shapes.schema.json#/properties/shelf", id="reference-into-the-file"),
    ],
)
def test_local_metaschema_with_a_reference_to_a_draft_3_file_is_refused(project, dialect, reference):
    project.write("shapes.schema.json", {"$schema": dialect, "properties": {"shelf": {"type": "string"}}})
    metaschema = {"$schema": DRAFT_2020_12, "properties": {"shelf": {"$ref": reference}}}
    manifest = list_with_broken_metaschema(project, metaschema)
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert "shapes.schema.json" in message
    assert re.search(NAMES_DRAFT_3, message), message
    assert project.read_files() == before


def test_local_metaschema_without_a_dialect_is_refused_when_invalid_in_draft_2020_12(project):
    # A list under items is valid in every draft before 2020-12, where items is one schema.
    manifest = list_with_broken_metaschema(project, {"properties": {"shelf": {"items": [{"type": "string"}]}}})
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert BROKEN_METASCHEMA in message
    assert re.search("shelf|items", message), message
    assert project.read_files() == before


@pytest.mark.parametrize(
    ("reference", "failing_part"),
    [
        pytest.param("absent-shapes.schema.json", "absent-shapes.schema.json", id="absent-file"),
        pytest.param("https://kitchen.example/absent", "https://kitchen.example/absent", id="unknown-id"),
        pytest.param("#/$defs/absent", "/$defs/absent", id="absent-definition"),
    ],
)
def test_local_metaschema_with_a_reference_to_an_absent_schema_is_refused(project, reference, failing_part):
    metaschema = {"$schema": DRAFT_2020_12, "properties": {"shelf": {"$ref": reference}}}
    manifest = list_with_broken_metaschema(project, metaschema)
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert BROKEN_METASCHEMA in message
    assert failing_part in message
    assert project.read_files() == before


@pytest.mark.parametrize(
    ("metaschema", "failing_part"),
    [
        pytest.param(
            {
                "$schema": DRAFT_2020_12,
                "additionalProperties": False,
                "properties": {"shelf": {"$ref": "#/additionalProperties/foo"}},
            },
            "#/additionalProperties/foo",
            id="pointer-through-a-boolean",
        ),
        pytest.param(
            {
                "$schema": DRAFT_2020_12,
                "allOf": [{"type": "object"}],
                "properties": {"shelf": {"$ref": "#/allOf/foo"}},
            },
            "#/allOf/foo",
            id="word-for-an-array-index",
        ),
        pytest.param(
            {"$schema": DRAFT_2020_12, "properties": {"shelf": {"$dynamicRef": "absent.schema.json#node"}}},
            "absent.schema.json",
            id="dynamic-reference",
        ),
        # Draft 7 keeps its definitions under definitions, so only the $ref leads to the one under $defs.
        pytest.param(
            {
                "$schema": DRAFT_07,
                "properties": {"shelf": {"$ref": "#/$defs/shelf"}},
                "$defs": {"shelf": {"$ref": "absent.schema.json"}},
            },
            "absent.schema.json",
            id="draft-7-definition-under-defs",
        ),
        pytest.param(
            {"$schema": DRAFT_2020_12, "properties": {"shelf": {"$ref": "http://[bad"}}},
            "http://[bad",
            id="malformed-url",
        ),
    ],
)
def test_local_metaschema_with_a_reference_that_leads_to_no_schema_is_refused(project, metaschema, failing_part):
    manifest = list_with_broken_metaschema(project, metaschema)
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert BROKEN_METASCHEMA in message
    assert failing_part in message
    assert project.read_files() == before


def test_reference_in_a_subdirectory_metaschema_is_not_looked_up_beside_the_manifest(project):
    (project.root / "schemas").mkdir()
    project.write("shapes.schema.json", {"$schema": DRAFT_2020_12, "type": "string"})
    metaschema = {"$schema": DRAFT_2020_12, "properties": {"shelf": {"$ref": "shapes.schema.json"}}}
    project.write(f"schemas/{BROKEN_METASCHEMA}", metaschema)
    manifest = project.list_entries({}, {"class": BROKEN, "metaschema": f"schemas/{BROKEN_METASCHEMA}"})
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert BROKEN_METASCHEMA in message
    assert "shapes.schema.json" in message
    assert project.read_files() == before


def test_local_metaschema_with_a_reference_to_an_unparsable_file_is_refused(project):
    project.write_text("shapes.schema.json", '{"type": ')
    metaschema = {"$schema": DRAFT_2020_12, "properties": {"shelf": {"$ref": "shapes.schema.json"}}}
    manifest = list_with_broken_metaschema(project, metaschema)
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert "shapes.schema.json" in message
    assert project.read_files() == before


def test_local_metaschema_with_a_reference_to_a_file_holding_a_list_is_refused(project):
    project.write("shapes.schema.json", [{"type": "string"}])
    metaschema = {"$schema": DRAFT_2020_12, "properties": {"shelf": {"$ref": "shapes.schema.json"}}}
    manifest = list_with_broken_metaschema(project, metaschema)
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert BROKEN_METASCHEMA in message
    assert "shapes.schema.json" in message
    assert project.read_files() == before


def test_local_metaschema_with_an_anchor_into_a_file_that_is_no_schema_is_refused(project):
    project.write("shapes.schema.json", {"properties": 5})
    metaschema = {"$schema": DRAFT_2020_12, "properties": {"shelf": {"$ref": "shapes.schema.json#node"}}}
    manifest = list_with_broken_metaschema(project, metaschema)
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert BROKEN_METASCHEMA in message
    assert "shapes.schema.json" in message
    assert re.search("#node|properties", message), message
    assert project.read_files() == before


@pytest.mark.parametrize(
    "depth",
    [
        pytest.param(sys.getrecursionlimit() + 1, id="one-over-the-limit"),
        pytest.param(100_000, id="far-over-the-limit"),
    ],
)
def test_local_metaschema_with_a_reference_to_a_file_nested_too_deeply_is_refused(project, depth):
    # One over the interpreter's limit, the file parses and is too deep for the dialect check. Far over it, the parser
    # cannot read it, except on Python 3.14 under a stack over about 8 MB, where it parses and the check is what fails.
    # Either way the error names the referenced file as the failing part (requirement 43).
    write_nested_metaschema(project, depth)
    metaschema = {"$schema": DRAFT_2020_12, "properties": {"shelf": {"$ref": "deep.schema.json"}}}
    manifest = list_with_broken_metaschema(project, metaschema)
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert BROKEN_METASCHEMA in message
    assert "deep.schema.json" in message
    assert project.read_files() == before


def test_refusal_of_an_unreadable_referenced_file_says_why(project):
    """The manifest, the metaschema and the reference stay the same, so only the reason can tell the messages apart."""
    metaschema = {"$schema": DRAFT_2020_12, "properties": {"shelf": {"$ref": "shapes.schema.json"}}}
    manifest = list_with_broken_metaschema(project, metaschema)
    absent = read_refusal(manifest)
    project.write_text("shapes.schema.json", '{"type": ')
    unparsable = read_refusal(manifest)
    project.write("shapes.schema.json", [{"type": "string"}])
    holding_a_list = read_refusal(manifest)
    write_nested_metaschema(project, 100_000, "shapes.schema.json")
    nested_too_deeply = read_refusal(manifest)
    messages = [absent, unparsable, holding_a_list, nested_too_deeply]
    assert len(set(messages)) == len(messages), messages


def test_unknown_url_a_local_metaschema_refers_to_is_refused_without_the_network(project, no_hosted_endpoint):
    url = "http://127.0.0.1:9/shapes.json"
    manifest = list_with_broken_metaschema(project, {"$schema": DRAFT_2020_12, "properties": {"shelf": {"$ref": url}}})
    assert url in read_refusal(manifest)


@pytest.mark.parametrize(
    "depth",
    [
        pytest.param(sys.getrecursionlimit() + 1, id="one-over-the-limit"),
        pytest.param(100_000, id="far-over-the-limit"),
    ],
)
def test_local_metaschema_nested_deeper_than_the_recursion_limit_is_refused(project, depth):
    write_nested_metaschema(project, depth)
    manifest = project.list_entries({}, {"class": BROKEN, "metaschema": "deep.schema.json"})
    before = project.read_files()
    assert BROKEN in read_refusal(manifest)
    assert project.read_files() == before


@pytest.mark.parametrize(
    "declaration",
    [
        "unit_types",
        "primary_unit_type",
        "views",
        "document_card",
        "render_header",
        "stub_line",
        "name_map_keys",
        "filter_keys",
        "tools",
    ],
)
def test_mapping_without_a_required_declaration_is_refused(project, kitchen_mapping, declaration):
    del kitchen_mapping[declaration]
    manifest = list_with_broken_mapping(project, kitchen_mapping)
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert declaration in message
    assert project.read_files() == before


@pytest.mark.parametrize(
    ("change", "failing_part"),
    [
        pytest.param({"colour": "red"}, "colour", id="unknown-field"),
        pytest.param({"name_map_keys": "recipes"}, "name_map_keys", id="text-for-a-list"),
        pytest.param({"views": {}}, "views", id="no-view"),
        pytest.param({"version": {"path": "$.book"}}, "accepts", id="version-location-alone"),
        pytest.param({"version": {"accepts": "1"}}, "version", id="accepted-versions-alone"),
    ],
)
def test_mapping_that_breaks_its_schema_is_refused(project, kitchen_mapping, change, failing_part):
    manifest = list_with_broken_mapping(project, {**kitchen_mapping, **change})
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert failing_part in message
    assert project.read_files() == before


@pytest.mark.parametrize(
    "mapping",
    [
        pytest.param("absent.mapping.json", id="absent"),
        pytest.param("unparsable.mapping.json", id="not-json"),
    ],
)
def test_mapping_file_that_cannot_be_read_is_refused(project, mapping):
    project.write_text("unparsable.mapping.json", '{"schema_version": ')
    manifest = project.list_entries({}, {"class": BROKEN, "mapping": mapping})
    before = project.read_files()
    assert BROKEN in read_refusal(manifest)
    assert project.read_files() == before


def test_mapping_path_with_a_null_byte_is_refused(project):
    manifest = project.list_entries({}, {"class": BROKEN, "mapping": "kitchen\0.mapping.json"})
    before = project.read_files()
    assert BROKEN in read_refusal(manifest)
    assert project.read_files() == before


@pytest.mark.parametrize(
    "location",
    [
        pytest.param(("unit_types", "recipe", "path"), id="unit-type"),
        pytest.param(("views", "short", 1, "path"), id="view-values"),
        pytest.param(("views", "whole", 0, "omit", 0), id="view-omission"),
        pytest.param(("document_card", "fields", 0, "path"), id="card-values"),
        pytest.param(("document_card", "fields", 1, "paths", 1), id="card-concatenated"),
        pytest.param(("document_card", "fields", 2, "path"), id="card-entries"),
        pytest.param(("document_card", "fields", 2, "detail"), id="card-entry-detail"),
        pytest.param(("document_card", "fields", 4, "path"), id="card-tally"),
        pytest.param(("component_schemas", "paths", 0), id="component-schemas"),
        pytest.param(("version", "path"), id="version"),
        pytest.param(("tools", "filters", "cuisine", "value", "path"), id="tool-filter"),
    ],
)
def test_jsonpath_that_does_not_parse_is_refused(project, kitchen_mapping, location):
    replace_at(kitchen_mapping, location, UNPARSABLE_PATH)
    manifest = list_with_broken_mapping(project, kitchen_mapping)
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert re.search(rf"{re.escape(UNPARSABLE_PATH)}|{location[0]}", message), message
    assert project.read_files() == before


def test_two_entries_naming_one_class_are_refused(project):
    first = {"class": "TwiceRetriever"}
    second = {"class": "TwiceRetriever", "metaschema": BUNDLED_IDS[0]}
    manifest = project.list_entries(first, second)
    before = project.read_files()
    assert "TwiceRetriever" in read_refusal(manifest)
    assert project.read_files() == before


@pytest.mark.parametrize(
    ("adapter", "failing_part"),
    [
        pytest.param("absent_kitchen_adapters:Adapter", "absent_kitchen_adapters", id="absent-module"),
        pytest.param("failing_adapters:Adapter", "failing_adapters", id="module-that-raises"),
        pytest.param("exiting_adapters:Adapter", "exiting_adapters", id="module-that-exits"),
        pytest.param("unusable_adapters:AbsentAdapter", "AbsentAdapter", id="absent-attribute"),
        pytest.param("unusable_adapters:NotAnAdapter", "NotAnAdapter", id="another-class"),
        pytest.param("unusable_adapters:build_adapter", "build_adapter", id="function"),
    ],
)
def test_entry_whose_adapter_is_unusable_is_refused(project, add_adapter_module, adapter, failing_part):
    add_adapter_module("unusable_adapters", UNUSABLE_ADAPTERS)
    add_adapter_module("failing_adapters", 'raise RuntimeError("the kitchen is closed")\n')
    add_adapter_module("exiting_adapters", "import sys\n\nsys.exit(0)\n")
    manifest = project.list_entries({}, {"class": BROKEN, "adapter": adapter})
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert failing_part in message
    assert project.read_files() == before


def test_manifest_that_does_not_parse_is_refused_naming_the_line(project):
    manifest = project.write_text(project.manifest.name, '{\n  "schema_version": "0.1.0"\n  "entries": []\n}\n')
    before = project.read_files()
    assert "line 3" in read_refusal(manifest)
    assert project.read_files() == before


@pytest.mark.parametrize(
    ("entry", "failing_part"),
    [
        pytest.param(
            {"class": BROKEN, "metaschema": "kitchen.schema.json", "mapping": "kitchen.mapping.json", "colour": "red"},
            "colour",
            id="unknown-field",
        ),
        pytest.param({"metaschema": "kitchen.schema.json", "mapping": "kitchen.mapping.json"}, "class", id="no-class"),
        pytest.param({"class": BROKEN, "mapping": "kitchen.mapping.json"}, "metaschema", id="no-metaschema"),
        pytest.param({"class": BROKEN, "metaschema": "kitchen.schema.json"}, "mapping", id="no-mapping"),
        pytest.param(
            {"class": "Broken Retriever", "metaschema": "kitchen.schema.json", "mapping": "kitchen.mapping.json"},
            "class",
            id="class-that-is-no-identifier",
        ),
        pytest.param(
            {
                "class": BROKEN,
                "metaschema": "kitchen.schema.json",
                "mapping": "kitchen.mapping.json",
                "adapter": "kitchen_adapters",
            },
            "adapter",
            id="adapter-without-an-attribute",
        ),
    ],
)
def test_entry_that_breaks_the_manifest_schema_is_refused(project, entry, failing_part):
    valid = {"class": "KitchenRetriever", "metaschema": "kitchen.schema.json", "mapping": "kitchen.mapping.json"}
    manifest = project.write(project.manifest.name, {"schema_version": "0.1.0", "entries": [valid, entry]})
    before = project.read_files()
    message = read_refusal(manifest)
    assert re.search(NAMES_THE_BROKEN_ENTRY, message), message
    assert failing_part in message
    assert project.read_files() == before


@pytest.mark.parametrize(
    ("content", "failing_part"),
    [
        pytest.param({"schema_version": "0.1.0", "entries": [], "colour": "red"}, "colour", id="unknown-field"),
        pytest.param({"schema_version": "0.1.0"}, "entries", id="no-entries"),
        pytest.param({"entries": []}, "schema_version", id="no-version"),
    ],
)
def test_manifest_that_breaks_its_schema_is_refused(project, content, failing_part):
    manifest = project.write(project.manifest.name, content)
    before = project.read_files()
    assert failing_part in read_refusal(manifest)
    assert project.read_files() == before


def test_refused_manifest_leaves_the_module_of_an_earlier_run_as_it_was(project):
    write_retrievers(project.list_entries({}))
    manifest = project.list_entries({}, {"class": BROKEN, "mapping": "absent.mapping.json"})
    before = project.read_files()
    read_refusal(manifest)
    assert project.read_files() == before


def test_generate_entry_is_refused_naming_the_generalization_phase(project):
    manifest = project.list_entries({}, {"class": BROKEN, "mapping": "generate"})
    before = project.read_files()
    message = read_refusal(manifest)
    assert BROKEN in message
    assert "generalization phase" in message.lower()
    assert project.read_files() == before


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"mapping": "kitchen\0.mapping.json"}, id="null-byte-in-the-mapping-path"),
        pytest.param({"metaschema": "deep.schema.json"}, id="deeply-nested-metaschema"),
    ],
)
def test_codegen_command_refuses_an_unreadable_file_without_a_traceback(project, change):
    write_nested_metaschema(project, 100_000)
    manifest = project.list_entries({}, {"class": BROKEN, **change})
    completed = subprocess.run(
        [sys.executable, "-m", "jsonrag.codegen", str(manifest)], capture_output=True, text=True, check=False
    )
    assert completed.returncode != 0
    assert BROKEN in completed.stderr
    assert "Traceback" not in completed.stderr


def test_codegen_command_fails_naming_the_refused_entry(project):
    manifest = project.list_entries({}, {"class": BROKEN, "mapping": "generate"})
    before = project.read_files()
    completed = subprocess.run(
        [sys.executable, "-m", "jsonrag.codegen", str(manifest)], capture_output=True, text=True, check=False
    )
    assert completed.returncode != 0
    assert BROKEN in completed.stderr
    assert project.read_files() == before
