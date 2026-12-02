"""The metaschemas the product bundles are complete without the network, carry their licence notice, and say where
they differ from the published files (core-promotion spec, requirements 2, 61 and 73)."""

import json
import re

import jsonpath
import pytest

OAS_3_1_BASE = "https://spec.openapis.org/oas/3.1/schema-base/2025-11-23"
OAS_3_1_FILES = ("oas-3.1-schema-base.json", "oas-3.1-schema.json", "oas-3.1-dialect.json", "oas-3.1-meta.json")

# The whole file at OAS_3_1_BASE, as the OpenAPI Initiative published it (copied on 2026-12-02).
PUBLISHED_SCHEMA_BASE = {
    "$id": "https://spec.openapis.org/oas/3.1/schema-base/2025-11-23",
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "description": "The description of OpenAPI v3.1.x Documents using the OpenAPI JSON Schema dialect",
    "$ref": "https://spec.openapis.org/oas/3.1/schema/2025-11-23",
    "properties": {"jsonSchemaDialect": {"$ref": "#/$defs/dialect"}},
    "$defs": {
        "dialect": {"const": "https://spec.openapis.org/oas/3.1/dialect/2024-11-10"},
        "schema": {
            "$dynamicAnchor": "meta",
            "$ref": "https://spec.openapis.org/oas/3.1/dialect/2024-11-10",
            "properties": {"$schema": {"$ref": "#/$defs/dialect"}},
        },
    },
}


def drop_comment(members):
    """A JSON object without its $comment, which is text and no rule."""
    return {key: value for key, value in members.items() if key != "$comment"}


def read_schema_base_text(directory):
    """The text the schema-base file has for a reader: its comments and descriptions."""
    schema = json.loads((directory / "oas-3.1-schema-base.json").read_text(encoding="utf-8"))
    return " ".join(jsonpath.findall("$..['$comment', 'description']", schema))


def read_notice(directory):
    return (directory / "NOTICE").read_text(encoding="utf-8")


def test_oas_3_1_metaschema_has_every_file_it_refers_to_bundled(package_directory):
    directory = package_directory / "metaschemas"
    schemas = [json.loads((directory / name).read_text(encoding="utf-8")) for name in OAS_3_1_FILES]
    # A $ref whose value is a dict defines a property named "$ref"; it is not a reference.
    references = [
        reference
        for schema in schemas
        for reference in jsonpath.findall("$..['$ref']", schema)
        if isinstance(reference, str)
    ]
    referred = {reference.split("#")[0] for reference in references}
    published = {reference for reference in referred if reference.startswith("https://spec.openapis.org/")}
    assert published | {OAS_3_1_BASE} == {schema["$id"] for schema in schemas}


def test_bundled_metaschemas_carry_the_openapi_initiative_apache_notice(package_directory):
    directory = package_directory / "metaschemas"
    texts = [(directory / name).read_text(encoding="utf-8") for name in ("LICENSE", "NOTICE")]
    notice = " ".join(" ".join(texts).lower().split())
    markers = ("apache license", "version 2.0", "openapi initiative")
    assert [marker for marker in markers if marker not in notice] == []


def test_schema_base_differs_from_the_published_file_only_in_its_two_dialect_rules(package_directory):
    text = (package_directory / "metaschemas" / "oas-3.1-schema-base.json").read_text(encoding="utf-8")
    schema_base = json.loads(text, object_hook=drop_comment)
    # The two rules are put back as published. What they accept is tested in test_oas_3_1_dialects.py.
    stated = schema_base["$defs"]["schema"]["properties"]["$schema"]
    stated["$ref"] = stated["$ref"].removeprefix(OAS_3_1_BASE)
    schema_base["$defs"]["dialect"] = {"const": "https://spec.openapis.org/oas/3.1/dialect/2024-11-10"}
    # The description may be what marks the file as modified.
    schema_base["description"] = PUBLISHED_SCHEMA_BASE["description"]
    assert schema_base == PUBLISHED_SCHEMA_BASE


@pytest.mark.parametrize(
    "read_text", [pytest.param(read_schema_base_text, id="file"), pytest.param(read_notice, id="notice")]
)
def test_modified_schema_base_is_marked_with_both_changes(package_directory, read_text):
    text = " ".join(read_text(package_directory / "metaschemas").lower().split())
    # That it is modified, the values the dialect definition allows, and the reference from a schema's $schema.
    markers = (r"\bmodified\b", r"dialect/base|dialect definition|two (\w+ )?values", r"\$schema")
    assert [marker for marker in markers if not re.search(marker, text)] == []
