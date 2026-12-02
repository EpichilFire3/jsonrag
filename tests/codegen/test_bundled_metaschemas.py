"""The metaschemas the product bundles are complete without the network and carry their licence notice
(core-promotion spec, requirement 2)."""

import json

import jsonpath

OAS_3_1_BASE = "https://spec.openapis.org/oas/3.1/schema-base/2025-11-23"
OAS_3_1_FILES = ("oas-3.1-schema-base.json", "oas-3.1-schema.json", "oas-3.1-dialect.json", "oas-3.1-meta.json")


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
