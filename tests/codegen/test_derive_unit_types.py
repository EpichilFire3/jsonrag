"""Which objects of the samples the derive command makes units, of what type, by what name, and the path that selects
each type.

Every metaschema and sample is written here and is no real format. Each case sits far from the rule's tunable numbers
(the 90%, the 10% and the two halves), so a rule with slightly other numbers picks the same types: the share each case
turns on is near 0 or near 1. The rule's results are read from the mapping file the command writes, and a path is
checked through the class codegen writes for that file, by the pointers its public find_pointers gives in each sample.
Every derive runs with every network connection refused.
"""

import json

import pytest
from derive_cases import (
    AUTUMN,
    CATALOG,
    CATALOG_METASCHEMA,
    DRAFT_04,
    DRAFT_2020_12,
    SPRING,
    STRING,
    Case,
    bind_derived,
    derive_case,
    words,
)

from jsonrag.mapping import load_mapping

ACTION = {"$ref": "#/$defs/action"}

# Actions are declared alike by the sibling keys get, post and delete of one object, which is no list or map member;
# they hold nearly all bytes and all prose. The four tags are more numerous and tiny.
SERVICE = Case(
    {
        "service.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {
                "service": STRING,
                "endpoint": {"type": "object", "properties": {"get": ACTION, "post": ACTION, "delete": ACTION}},
                "tags": {"type": "array", "items": {"$ref": "#/$defs/tag"}},
            },
            "$defs": {
                "action": {"type": "object", "properties": {"summary": STRING, "description": STRING}},
                "tag": {"type": "object", "properties": {"name": STRING}},
            },
        }
    },
    "service.schema.json",
    {
        "service.json": {
            "service": "Parcels",
            "endpoint": {
                "get": {"summary": "Read a parcel", "description": words("read", 30)},
                "post": {"summary": "Send a parcel", "description": words("send", 30)},
                "delete": {"summary": "Drop a parcel", "description": words("drop", 30)},
            },
            "tags": [{"name": "a"}, {"name": "b"}, {"name": "c"}, {"name": "d"}],
        }
    },
)

BOOK_METASCHEMA = {
    "$schema": DRAFT_2020_12,
    "type": "object",
    "properties": {"chapters": {"type": "array", "items": {"$ref": "#/$defs/chapter"}}},
    "$defs": {
        "chapter": {
            "type": "object",
            "properties": {
                "title": STRING,
                "abstract": STRING,
                "notes": {"type": "array", "items": {"$ref": "#/$defs/note"}},
            },
        },
        "note": {"type": "object", "properties": {"text": STRING}},
    },
}

# Two chapters of three 60-word notes: a chapter is little more than its notes, so the notes score within any window
# of the best, and they are three times as numerous. The two-word titles differ.
NOTED_BOOK = Case(
    {"book.schema.json": BOOK_METASCHEMA},
    "book.schema.json",
    {
        "book.json": {
            "chapters": [
                {
                    "title": "First steps",
                    "notes": [
                        {"text": words("first", 60)},
                        {"text": words("second", 60)},
                        {"text": words("third", 60)},
                    ],
                },
                {
                    "title": "Next steps",
                    "notes": [
                        {"text": words("fourth", 60)},
                        {"text": words("fifth", 60)},
                        {"text": words("sixth", 60)},
                    ],
                },
            ]
        }
    },
)

TINY_NOTES = [{"text": f"n{index}"} for index in range(6)]

# Two chapters with a 40-word abstract each and six one-word notes: the notes are numerous, hold no prose and a small
# share of the bytes.
OUTLINE = Case(
    {"book.schema.json": BOOK_METASCHEMA},
    "book.schema.json",
    {
        "outline.json": {
            "chapters": [
                {"title": "First steps", "abstract": words("opening", 40), "notes": TINY_NOTES},
                {"title": "Next steps", "abstract": words("closing", 40), "notes": TINY_NOTES},
            ]
        }
    },
)

REPORT_METASCHEMA = {
    "$schema": DRAFT_2020_12,
    "type": "object",
    "properties": {
        "preamble": STRING,
        "findings": {"type": "array", "items": {"$ref": "#/$defs/finding"}},
        "checks": {"type": "array", "items": {"$ref": "#/$defs/check"}},
        "tags": {"type": "array", "items": {"$ref": "#/$defs/tag"}},
    },
    "$defs": {
        "finding": {"type": "object", "properties": {"message": STRING, "location": STRING}},
        "check": {"type": "object", "properties": {"id": STRING, "help": STRING}},
        "tag": {"type": "object", "properties": {"k": STRING}},
    },
}
FINDINGS = {"findings": [{"message": words(f"issue{n}x", 30), "location": f"src/app.py:{n}"} for n in range(5)]}
CHECKS = {"checks": [{"id": f"C{n}", "help": words(f"help{n}x", 30)} for n in range(3)]}
# A 600-word preamble outside any unit and two one-letter tags: the tags hold well under 10% of this sample.
TAGGED = {"preamble": words("intro", 600), "tags": [{"k": "a"}, {"k": "b"}]}

# Findings fill the first sample and checks the second, where findings hold nothing: the checks are found when the
# second sample is pooled again.
REPORT = Case(
    {"report.schema.json": REPORT_METASCHEMA}, "report.schema.json", {"findings.json": FINDINGS, "checks.json": CHECKS}
)
TAGGED_REPORT = Case(
    {"report.schema.json": REPORT_METASCHEMA}, "report.schema.json", {"findings.json": FINDINGS, "tagged.json": TAGGED}
)

# Two forms of the map's values told apart by the constant resource_type; they share no definition.
PROJECT = Case(
    {
        "project.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {
                "nodes": {
                    "type": "object",
                    "additionalProperties": {"oneOf": [{"$ref": "#/$defs/modelNode"}, {"$ref": "#/$defs/testNode"}]},
                }
            },
            "$defs": {
                "modelNode": {
                    "type": "object",
                    "required": ["resource_type", "name"],
                    "properties": {"resource_type": {"const": "model"}, "name": STRING, "sql": STRING},
                },
                "testNode": {
                    "type": "object",
                    "required": ["resource_type", "name"],
                    "properties": {
                        "resource_type": {"const": "test"},
                        "name": STRING,
                        "severity": {"enum": ["warn", "error"]},
                    },
                },
            },
        }
    },
    "project.schema.json",
    {
        "project.json": {
            "nodes": {
                "model.shop.orders": {"resource_type": "model", "name": "orders", "sql": words("select", 20)},
                "model.shop.customers": {"resource_type": "model", "name": "customers", "sql": words("from", 20)},
                "test.shop.unique_orders": {"resource_type": "test", "name": "unique_orders", "severity": "error"},
                "test.shop.not_null_customers": {
                    "resource_type": "test",
                    "name": "not_null_customers",
                    "severity": "warn",
                },
            }
        }
    },
)

# Two forms of the map's values with no constant between them and no shared definition, under a camelCase key.
WORKFLOW = Case(
    {
        "workflow.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "required": ["buildJobs"],
            "properties": {
                "name": STRING,
                "buildJobs": {
                    "type": "object",
                    "additionalProperties": {"oneOf": [{"$ref": "#/$defs/runnerJob"}, {"$ref": "#/$defs/calledJob"}]},
                },
            },
            "$defs": {
                "runnerJob": {
                    "type": "object",
                    "required": ["runs-on"],
                    "properties": {"runs-on": STRING, "script": STRING},
                },
                "calledJob": {
                    "type": "object",
                    "required": ["uses"],
                    "properties": {"uses": STRING, "with": {"type": "object", "additionalProperties": STRING}},
                },
            },
        }
    },
    "workflow.schema.json",
    {
        "workflow.json": {
            "name": "CI",
            "buildJobs": {
                "lint": {"runs-on": "ubuntu-latest", "script": "ruff check ."},
                "test": {"runs-on": "ubuntu-latest", "script": "pytest -q"},
                "release": {"uses": "org/pipelines/release.yml@v1", "with": {"tag": "v1"}},
            },
        }
    },
)

# The list's members are a definition that is a whole file.
BOARD = Case(
    {
        "board.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {"widgets": {"type": "array", "items": {"$ref": "widget.json"}}},
        },
        "widget.json": {"$schema": DRAFT_2020_12, "type": "object", "properties": {"label": STRING, "colour": STRING}},
    },
    "board.schema.json",
    {
        "board.json": {
            "widgets": [
                {"label": "Dial", "colour": "red"},
                {"label": "Knob", "colour": "blue"},
                {"label": "Lever", "colour": "green"},
            ]
        }
    },
)


def call(name, method, path):
    return {
        "name": name,
        "request": {
            "method": method,
            "url": f"https://api.example{path}",
            "description": words(name.replace(" ", "").lower(), 30),
        },
    }


# A list whose members are folders or requests, folders holding the same list: every folder holds requests.
COLLECTION = Case(
    {
        "collection.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {"entries": {"$ref": "#/$defs/entries"}},
            "$defs": {
                "entries": {
                    "type": "array",
                    "items": {"oneOf": [{"$ref": "#/$defs/folder"}, {"$ref": "#/$defs/request"}]},
                },
                "folder": {
                    "type": "object",
                    "required": ["name", "entries"],
                    "properties": {"name": STRING, "entries": {"$ref": "#/$defs/entries"}},
                },
                "request": {
                    "type": "object",
                    "required": ["name", "request"],
                    "properties": {
                        "name": STRING,
                        "request": {
                            "type": "object",
                            "properties": {"method": {"enum": ["GET", "POST"]}, "url": STRING, "description": STRING},
                        },
                    },
                },
            },
        }
    },
    "collection.schema.json",
    {
        "collection.json": {
            "entries": [
                {
                    "name": "Users",
                    "entries": [
                        call("List users", "GET", "/users"),
                        call("Add user", "POST", "/users"),
                        call("Read user", "GET", "/users/1"),
                    ],
                },
                {
                    "name": "Orders",
                    "entries": [
                        call("List orders", "GET", "/orders"),
                        call("Add order", "POST", "/orders"),
                        call("Read order", "GET", "/orders/1"),
                    ],
                },
                call("Ping", "GET", "/ping"),
            ]
        }
    },
)

# Two parts in one sample and one in the other: the candidate occurs twice within one sample.
TWICE = Case(
    {"catalog.schema.json": CATALOG_METASCHEMA},
    "catalog.schema.json",
    {"pair.json": {**SPRING, "parts": SPRING["parts"][:2]}, "single.json": {**AUTUMN, "parts": AUTUMN["parts"][:1]}},
)

DRAFT_4 = Case(
    {
        "draft4.schema.json": {
            "$schema": DRAFT_04,
            "type": "object",
            "properties": {"parts": {"type": "array", "items": {"$ref": "#/definitions/partRecord"}}},
            "definitions": {
                "partRecord": {
                    "type": "object",
                    "properties": {"code": STRING, "kind": {"enum": ["bolt", "nut", "washer"]}},
                }
            },
        }
    },
    "draft4.schema.json",
    {"parts.json": {"parts": [{"code": "BX-1", "kind": "bolt"}, {"code": "NT-2", "kind": "nut"}]}},
)

# Cells declare only numbers; each also holds a distinct string the metaschema does not declare.
GRID = Case(
    {
        "grid.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {"cells": {"type": "array", "items": {"$ref": "#/$defs/cell"}}},
            "$defs": {"cell": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}}},
        }
    },
    "grid.schema.json",
    {
        "grid.json": {
            "cells": [
                {"x": 0, "y": 0, "nickname": "alpha"},
                {"x": 1, "y": 0, "nickname": "beta"},
                {"x": 0, "y": 1, "nickname": "gamma"},
            ]
        }
    },
)

PARTS = ["/parts/0", "/parts/1", "/parts/2"]
REQUESTS = [
    "/entries/0/entries/0",
    "/entries/0/entries/1",
    "/entries/0/entries/2",
    "/entries/1/entries/0",
    "/entries/1/entries/1",
    "/entries/1/entries/2",
    "/entries/2",
]
MODEL_NODES = ["/nodes/model.shop.orders", "/nodes/model.shop.customers"]
TEST_NODES = ["/nodes/test.shop.unique_orders", "/nodes/test.shop.not_null_customers"]
FINDING_POINTERS = ["/findings/0", "/findings/1", "/findings/2", "/findings/3", "/findings/4"]


@pytest.mark.parametrize(
    ("case", "primary"),
    [
        pytest.param(CATALOG, ["part_record"], id="list-member-named-after-its-definition-in-snake-case"),
        pytest.param(TWICE, ["part_record"], id="candidate-exactly-twice-in-one-sample"),
        pytest.param(SERVICE, ["action"], id="sibling-keys-type-with-the-best-score"),
        pytest.param(NOTED_BOOK, ["note"], id="most-numerous-member-within-90-percent"),
        pytest.param(OUTLINE, ["chapter"], id="best-list-member-far-above-a-numerous-trivial-one"),
        pytest.param(REPORT, ["check", "finding"], id="second-type-from-the-pooled-samples"),
        pytest.param(TAGGED_REPORT, ["finding"], id="pooling-stops-below-10-percent"),
        pytest.param(PROJECT, ["model_node", "test_node"], id="forms-with-a-constant-one-type-per-definition"),
        pytest.param(WORKFLOW, ["build_jobs"], id="forms-without-a-constant-named-after-the-map-key"),
        pytest.param(BOARD, ["widget"], id="whole-file-definition-named-after-the-file"),
        pytest.param(COLLECTION, ["request"], id="folder-splits-off-from-requests"),
        pytest.param(DRAFT_4, ["part_record"], id="draft-4-metaschema"),
    ],
)
def test_primary_unit_types_follow_the_unit_rule(project, no_hosted_endpoint, case, primary):
    mapping = load_mapping(derive_case(project, case))
    assert sorted(mapping.primary_unit_types) == primary


@pytest.mark.parametrize(
    ("case", "enclosing"),
    [
        pytest.param(NOTED_BOOK, "chapter", id="chapter-holding-notes"),
        pytest.param(COLLECTION, "folder", id="folder-holding-requests"),
    ],
)
def test_enclosing_member_is_a_non_primary_unit_type(project, no_hosted_endpoint, case, enclosing):
    mapping = load_mapping(derive_case(project, case))
    assert (enclosing in mapping.unit_types, enclosing in mapping.primary_unit_types) == (True, False)


def test_forms_told_apart_by_a_constant_are_one_type_each(project, no_hosted_endpoint):
    mapping = load_mapping(derive_case(project, PROJECT))
    assert sorted(set(mapping.unit_types) & {"nodes", "model_node", "test_node"}) == ["model_node", "test_node"]


def test_constant_that_tells_forms_apart_is_a_closed_filter(project, no_hosted_endpoint):
    mapping = load_mapping(derive_case(project, PROJECT))
    assert "resource_type" in mapping.filter_keys


@pytest.mark.parametrize(
    ("case", "sample", "unit_type", "pointers"),
    [
        pytest.param(CATALOG, "spring.json", "part_record", PARTS, id="catalog-spring"),
        pytest.param(CATALOG, "autumn.json", "part_record", PARTS, id="catalog-autumn"),
        pytest.param(
            SERVICE,
            "service.json",
            "action",
            ["/endpoint/get", "/endpoint/post", "/endpoint/delete"],
            id="sibling-actions",
        ),
        pytest.param(PROJECT, "project.json", "model_node", MODEL_NODES, id="constant-forms-models"),
        pytest.param(PROJECT, "project.json", "test_node", TEST_NODES, id="constant-forms-tests"),
        pytest.param(
            WORKFLOW,
            "workflow.json",
            "build_jobs",
            ["/buildJobs/lint", "/buildJobs/test", "/buildJobs/release"],
            id="map-forms",
        ),
        pytest.param(COLLECTION, "collection.json", "request", REQUESTS, id="nested-requests"),
        pytest.param(COLLECTION, "collection.json", "folder", ["/entries/0", "/entries/1"], id="folders"),
        pytest.param(REPORT, "findings.json", "finding", FINDING_POINTERS, id="findings-first"),
        pytest.param(REPORT, "checks.json", "check", ["/checks/0", "/checks/1", "/checks/2"], id="checks-second"),
        pytest.param(REPORT, "checks.json", "finding", [], id="findings-absent"),
    ],
)
def test_unit_path_selects_exactly_the_units_of_its_type(
    project, import_file, no_hosted_endpoint, case, sample, unit_type, pointers
):
    output = derive_case(project, case)
    path = json.loads(output.read_text(encoding="utf-8"))["unit_types"][unit_type]["path"]
    retriever = bind_derived(project, import_file, case, output)(json.dumps(case.samples[sample]))
    assert sorted(retriever.find_pointers(path)) == sorted(pointers)


@pytest.mark.parametrize(
    ("case", "sample", "names"),
    [
        pytest.param(
            PROJECT,
            "project.json",
            {
                "/nodes/model.shop.orders": "model.shop.orders",
                "/nodes/model.shop.customers": "model.shop.customers",
                "/nodes/test.shop.unique_orders": "test.shop.unique_orders",
                "/nodes/test.shop.not_null_customers": "test.shop.not_null_customers",
            },
            id="name-map-key",
        ),
        pytest.param(
            CATALOG,
            "spring.json",
            {"/parts/0": "BX-1", "/parts/1": "NT-2", "/parts/2": "WS-3"},
            id="most-distinct-declared-string",
        ),
        pytest.param(
            GRID,
            "grid.json",
            {"/cells/0": "/cells/0", "/cells/1": "/cells/1", "/cells/2": "/cells/2"},
            id="pointer-without-a-declared-string",
        ),
    ],
)
def test_display_name_follows_the_naming_rule(project, import_file, no_hosted_endpoint, case, sample, names):
    output = derive_case(project, case)
    retriever = bind_derived(project, import_file, case, output)(
        json.dumps(case.samples[sample]), whole_document=False, rest_unit=False, result_cap=10
    )
    context = retriever.retrieve("which unit is this")
    assert {result.pointers[0]: result.display_name for result in context.results} == names
