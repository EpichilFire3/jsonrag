"""The package holds no metaschema written by a third party; the downloaded ones are complete without the network, and the
modified schema-base says where it differs from the published file (generalization spec, Behaviour 50 to 52; core-promotion
spec, requirements 2, 61 and 73).

The downloaded files are read from the directory the download command fills, as every shipped class reads them. The notice
of the sources and licences is the adapter guide's (Addendum 2), so no NOTICE file is read here.
"""

import hashlib
import json
import re

import jsonpath
import pytest
from metaschema_homes import OAS_3_1_BASE, PUBLISHED_SCHEMA_BASE

from jsonrag.metaschema_files import FILES, metaschema_directory

OAS_3_1_FILES = ("oas-3.1-schema-base.json", "oas-3.1-schema.json", "oas-3.1-dialect.json", "oas-3.1-meta.json")
# Metaschemas the package bundled before they were downloaded, by the $id (id in draft 4) each states.
ONCE_BUNDLED = {
    "http://swagger.io/v2/schema.json",
    "https://spec.openapis.org/oas/3.0/schema/2024-10-18",
    OAS_3_1_BASE,
}


def drop_comment(members):
    """A JSON object without its $comment, which is text and no rule."""
    return {key: value for key, value in members.items() if key != "$comment"}


def read_schema_base(**options):
    """The modified schema-base as the download command leaves it."""
    return json.loads((metaschema_directory() / "oas-3.1-schema-base.json").read_text(encoding="utf-8"), **options)


def read_identifiers(content):
    """The $id and id a JSON file states at its root, an empty fragment left off."""
    schema = json.loads(content)
    stated = [schema.get("$id"), schema.get("id")] if isinstance(schema, dict) else []
    return {identifier.rstrip("#") for identifier in stated if isinstance(identifier, str)}


def test_package_holds_no_metaschema_written_by_a_third_party(package_directory):
    downloadable = {entry.id for entry in FILES}
    pinned = {digest for entry in FILES for digest in (entry.sha256, entry.source_sha256)}
    held = {str(path): path.read_bytes() for path in package_directory.rglob("*.json")}
    third_party = [
        name
        for name, content in held.items()
        if hashlib.sha256(content).hexdigest() in pinned or read_identifiers(content) & (downloadable | ONCE_BUNDLED)
    ]
    assert third_party == []


@pytest.mark.parametrize(
    ("name", "sha256"),
    [
        pytest.param(
            "oas-3.1-schema-base.json",
            "09decb4d97e452c02a65ffe6b982413307129998bb3e551fdb04adc416fb1123",
            id="oas-3.1-schema-base",
        ),
        pytest.param(
            "kubernetes-crd-v1.json",
            "1f9d41464808fe9ab1640624499e45100fe4bd8b39f14b9d35bc8a1d89730eee",
            id="kubernetes-crd-v1",
        ),
    ],
)
def test_file_the_command_made_is_byte_identical_to_the_one_the_package_bundled(name, sha256):
    # Behaviour 51. Each sha256 is of the file in the package at the commit before this addendum's work.
    assert hashlib.sha256((metaschema_directory() / name).read_bytes()).hexdigest() == sha256


def test_oas_3_1_metaschema_has_every_file_it_refers_to_downloaded():
    directory = metaschema_directory()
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


def test_schema_base_differs_from_the_published_file_only_in_its_two_dialect_rules():
    schema_base = read_schema_base(object_hook=drop_comment)
    # The two rules are put back as published. What they accept is tested in test_oas_3_1_dialects.py.
    stated = schema_base["$defs"]["schema"]["properties"]["$schema"]
    stated["$ref"] = stated["$ref"].removeprefix(OAS_3_1_BASE)
    schema_base["$defs"]["dialect"] = {"const": "https://spec.openapis.org/oas/3.1/dialect/2024-11-10"}
    # The description may be what marks the file as modified.
    schema_base["description"] = PUBLISHED_SCHEMA_BASE["description"]
    assert schema_base == PUBLISHED_SCHEMA_BASE


def test_modified_schema_base_is_marked_with_both_changes():
    # What the file says to a reader: its comments and descriptions.
    text = " ".join(" ".join(jsonpath.findall("$..['$comment', 'description']", read_schema_base())).lower().split())
    # That it is modified, the values the dialect definition allows, and the reference from a schema's $schema.
    markers = (r"\bmodified\b", r"dialect/base|dialect definition|two (\w+ )?values", r"\$schema")
    assert [marker for marker in markers if not re.search(marker, text)] == []
