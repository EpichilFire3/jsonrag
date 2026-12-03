"""A metaschema split over local files works the same at codegen and at build, and draft 3 anywhere stops codegen
(generalization spec, Technical constraints on metaschema files; ticket #131's criteria from #121 and #122).

Each metaschema holds an inventory whose components have a `measure`, declared behind a reference. A document whose
measure is at the bound builds and one past it is refused, so the build can only tell them apart by resolving the
reference as codegen did and under the dialect codegen read it in. No value past a bound is a coercible error: no
lossless conversion makes it valid.
"""

import json
import re

import pytest

from jsonrag.codegen import CodegenError, write_retrievers
from jsonrag.validation import DocumentRefused

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
DRAFT_07 = "http://json-schema.org/draft-07/schema#"
DRAFT_04 = "http://json-schema.org/draft-04/schema#"
DRAFT_03 = "http://json-schema.org/draft-03/schema#"
NAMES_DRAFT_3 = r"[Dd]raft[ -]?0?3\b"
BROKEN = "BrokenRetriever"
MAIN = "inventory.schema.json"


def holding(dialect, measure, **keys):
    """An inventory metaschema of a dialect whose components' measure is the schema given."""
    component = {"type": "object", "properties": {"name": {"type": "string"}, "measure": measure}}
    return {
        "$schema": dialect,
        **keys,
        "type": "object",
        "properties": {"components": {"type": "array", "items": component}},
    }


TWO_COMPANIONS = {
    MAIN: holding(DRAFT_2020_12, {"$ref": "measures.schema.json#/$defs/measure"}),
    "measures.schema.json": {
        "$schema": DRAFT_2020_12,
        "$defs": {"measure": {"$ref": "limits.schema.json#/$defs/limit"}},
    },
    "limits.schema.json": {"$schema": DRAFT_2020_12, "$defs": {"limit": {"type": "integer", "maximum": 10}}},
}
# A boolean exclusiveMinimum is valid in draft 4 alone.
UNDECLARED_UNDER_DRAFT_4 = {
    MAIN: holding(DRAFT_04, {"$ref": "measures.schema.json#/definitions/measure"}),
    "measures.schema.json": {"definitions": {"measure": {"type": "number", "minimum": 5, "exclusiveMinimum": True}}},
}
# A list under items checks each position in draft 7, and is not valid in draft 2020-12.
UNDECLARED_UNDER_DRAFT_7 = {
    MAIN: holding(DRAFT_07, {"$ref": "measures.schema.json#/definitions/measure"}),
    "measures.schema.json": {
        "definitions": {"measure": {"type": "array", "items": [{"type": "string"}, {"type": "integer"}]}}
    },
}
# Against the root the reference would reach the maximum of 100; against the nested id, that of 10.
NESTED_DRAFT_4_ID = {
    MAIN: {
        "$schema": DRAFT_04,
        "id": "http://inventory.example/root.json",
        "type": "object",
        "definitions": {"measure": {"type": "integer", "maximum": 100}},
        "properties": {
            "components": {
                "type": "array",
                "items": {
                    "id": "http://inventory.example/parts/component.json",
                    "type": "object",
                    "definitions": {"measure": {"type": "integer", "maximum": 10}},
                    "properties": {"name": {"type": "string"}, "measure": {"$ref": "#/definitions/measure"}},
                },
            }
        },
    }
}
URN_ID = {
    MAIN: holding(
        DRAFT_2020_12,
        {"$ref": "#/$defs/measure"},
        **{"$id": "urn:example:inventory", "$defs": {"measure": {"type": "integer", "maximum": 10}}},
    )
}
# The companion declares neither a dialect nor an id, and its measure refers to its own limit. Against the companion the
# reference reaches the maximum of 10; against the root file, which holds a limit of its own, that of 100.
UNDECLARED_SAME_FILE_REF = {
    MAIN: holding(
        DRAFT_2020_12,
        {"$ref": "measures.schema.json#/$defs/measure"},
        **{"$defs": {"limit": {"type": "integer", "maximum": 100}}},
    ),
    "measures.schema.json": {
        "$defs": {"measure": {"$ref": "#/$defs/limit"}, "limit": {"type": "integer", "maximum": 10}}
    },
}

SPLIT_METASCHEMAS = [
    pytest.param(TWO_COMPANIONS, 10, 11, id="two-companions"),
    pytest.param(UNDECLARED_UNDER_DRAFT_4, 6, 5, id="companion-without-dialect-under-draft-4"),
    pytest.param(
        UNDECLARED_UNDER_DRAFT_7, ["metre", 1], ["metre", "one"], id="companion-without-dialect-under-draft-7"
    ),
    pytest.param(NESTED_DRAFT_4_ID, 10, 11, id="nested-draft-4-id"),
    pytest.param(URN_ID, 10, 11, id="urn-id"),
    pytest.param(
        UNDECLARED_SAME_FILE_REF,
        10,
        11,
        id="same-file-reference-in-a-companion-without-dialect-or-id",
    ),
]


@pytest.mark.parametrize(("files", "accepted", "refused"), SPLIT_METASCHEMAS)
def test_value_behind_a_local_reference_is_built(
    bind_class, inventory_mapping, no_hosted_endpoint, files, accepted, refused
):
    document = json.dumps({"components": [{"name": "ruler", "measure": accepted}]})
    retriever = bind_class(files, inventory_mapping, MAIN)(document)
    assert retriever.get("/components/0/measure").value == accepted


@pytest.mark.parametrize(("files", "accepted", "refused"), SPLIT_METASCHEMAS)
def test_value_behind_a_local_reference_is_refused_as_at_codegen(
    bind_class, inventory_mapping, no_hosted_endpoint, files, accepted, refused
):
    retriever_class = bind_class(files, inventory_mapping, MAIN)
    document = json.dumps({"components": [{"name": "ruler", "measure": refused}]})
    with pytest.raises(DocumentRefused):
        retriever_class(document)


OLD_RESOURCE = {"$id": "https://inventory.example/old", "$schema": DRAFT_03, "type": "string"}


@pytest.mark.parametrize(
    "files",
    [
        pytest.param(
            {"broken.schema.json": holding(DRAFT_2020_12, {"type": "integer"}, **{"$defs": {"old": OLD_RESOURCE}})},
            id="embedded-resource-in-the-metaschema",
        ),
        pytest.param(
            {
                "broken.schema.json": holding(
                    DRAFT_2020_12, {"type": "integer"}, **{"$defs": {"old": {"$schema": DRAFT_03, "type": "string"}}}
                )
            },
            id="subschema-of-the-metaschema",
        ),
        pytest.param(
            {
                "broken.schema.json": holding(DRAFT_2020_12, {"$ref": "measures.schema.json#/$defs/measure"}),
                "measures.schema.json": {
                    "$schema": DRAFT_2020_12,
                    "$defs": {"measure": {"type": "integer"}, "old": OLD_RESOURCE},
                },
            },
            id="embedded-resource-in-a-referenced-file",
        ),
    ],
)
def test_metaschema_that_declares_draft_3_anywhere_is_refused(project, files):
    for name, content in files.items():
        project.write(name, content)
    manifest = project.list_entries({}, {"class": BROKEN, "metaschema": "broken.schema.json"})
    before = project.read_files()
    with pytest.raises(CodegenError) as refusal:
        write_retrievers(manifest)
    assert re.search(NAMES_DRAFT_3, str(refusal.value)), str(refusal.value)
    assert project.read_files() == before
