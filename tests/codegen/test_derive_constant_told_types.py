"""Derive gives a list several unit types when its items are different named definitions told apart by a constant: one
unit type per definition, named after it. It also looks one property deep: when every item holds, under one property,
such definitions, the unit types are rooted at that property. A list whose items share one definition stays one unit
type, with the constant as a closed filter.

Every metaschema and sample is written here and is no real format. Each definition's name is one lower-case word, so its
unit type's name is the same word under the naming rule test_derive_unit_types.py checks. NODES is shaped like dbt's
manifest, whose nodes sit in a name map keyed by their unique id and are told apart by `resource_type`; INLINE_NODES is
dbt's real inline shape, titled forms with no definition name, each named after its title in snake case; SHARED_NODES is
that shape with two forms sharing one constant, which are one type named after the value. A unit type's path
is checked through the class codegen writes for the derived mapping, by the pointers its public find_pointers gives in
the sample. Every derive runs with every network connection refused.
"""

import json

import pytest
from derive_cases import DRAFT_2020_12, STRING, Case, bind_derived, derive_case, words

from jsonrag.mapping import load_mapping

VISIT = {
    "type": "object",
    "required": ["kind", "id"],
    "properties": {"kind": {"const": "visit"}, "id": STRING, "notes": STRING},
}
INVOICE = {
    "type": "object",
    "required": ["kind", "id"],
    "properties": {"kind": {"const": "invoice"}, "id": STRING, "amount": {"type": "number"}, "memo": STRING},
}
FORMS = {"oneOf": [{"$ref": "#/$defs/visit"}, {"$ref": "#/$defs/invoice"}]}


def visit(number):
    return {"kind": "visit", "id": f"V{number}", "notes": words(f"visit{number}x", 20)}


def invoice(number):
    return {"kind": "invoice", "id": f"I{number}", "amount": 10 * number, "memo": words(f"memo{number}x", 20)}


# The list's items are visits and invoices, told apart by `kind`.
RECORDS = Case(
    {
        "records.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {"records": {"type": "array", "items": FORMS}},
            "$defs": {"visit": VISIT, "invoice": INVOICE},
        }
    },
    "records.schema.json",
    {"records.json": {"records": [visit(1), invoice(1), visit(2), invoice(2), visit(3), invoice(3)]}},
)

# Every item of the list holds, under `resource`, a visit or an invoice; `address` sits beside it on the item.
SLOTS = Case(
    {
        "slots.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {"entries": {"type": "array", "items": {"$ref": "#/$defs/slot"}}},
            "$defs": {
                "slot": {
                    "type": "object",
                    "required": ["resource"],
                    "properties": {"address": STRING, "resource": FORMS},
                },
                "visit": VISIT,
                "invoice": INVOICE,
            },
        }
    },
    "slots.schema.json",
    {
        "slots.json": {
            "entries": [
                {"address": f"slot-{index}", "resource": resource}
                for index, resource in enumerate([visit(1), invoice(1), visit(2), invoice(2), visit(3), invoice(3)])
            ]
        }
    },
)

# dbt's shape: nodes in a name map keyed by unique id, told apart by the constant resource_type.
NODES = Case(
    {
        "nodes.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {
                "nodes": {
                    "type": "object",
                    "additionalProperties": {"oneOf": [{"$ref": "#/$defs/model"}, {"$ref": "#/$defs/seed"}]},
                }
            },
            "$defs": {
                "model": {
                    "type": "object",
                    "required": ["resource_type", "name"],
                    "properties": {"resource_type": {"const": "model"}, "name": STRING, "raw_code": STRING},
                },
                "seed": {
                    "type": "object",
                    "required": ["resource_type", "name"],
                    "properties": {"resource_type": {"const": "seed"}, "name": STRING, "path": STRING},
                },
            },
        }
    },
    "nodes.schema.json",
    {
        "nodes.json": {
            "nodes": {
                "model.shop.orders": {"resource_type": "model", "name": "orders", "raw_code": words("select", 20)},
                "model.shop.customers": {"resource_type": "model", "name": "customers", "raw_code": words("from", 20)},
                "model.shop.payments": {"resource_type": "model", "name": "payments", "raw_code": words("join", 20)},
                "seed.shop.countries": {"resource_type": "seed", "name": "countries", "path": "seeds/countries.csv"},
                "seed.shop.currencies": {"resource_type": "seed", "name": "currencies", "path": "seeds/currencies.csv"},
            }
        }
    },
)

# dbt's real inline shape: the forms are written in an anyOf under the name map's additionalProperties, each with a
# title and a resource_type constant, and the metaschema has no $defs, so no form has a definition name. Each unit type
# is named after its form's title in snake case; HookNode's constant differs from its title, so the name is the title's.
INLINE_NODES = Case(
    {
        "inline_nodes.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {
                "nodes": {
                    "type": "object",
                    "additionalProperties": {
                        "anyOf": [
                            {
                                "title": "Seed",
                                "type": "object",
                                "required": ["resource_type", "name"],
                                "properties": {"resource_type": {"const": "seed"}, "name": STRING, "path": STRING},
                            },
                            {
                                "title": "Model",
                                "type": "object",
                                "required": ["resource_type", "name"],
                                "properties": {
                                    "resource_type": {"const": "model"},
                                    "name": STRING,
                                    "raw_code": STRING,
                                },
                            },
                            {
                                "title": "HookNode",
                                "type": "object",
                                "required": ["resource_type", "name"],
                                "properties": {
                                    "resource_type": {"const": "operation"},
                                    "name": STRING,
                                    "index": {"type": "integer"},
                                },
                            },
                        ]
                    },
                }
            },
        }
    },
    "inline_nodes.schema.json",
    {
        "inline_nodes.json": {
            "nodes": {
                "model.shop.orders": {"resource_type": "model", "name": "orders", "raw_code": words("select", 20)},
                "model.shop.customers": {"resource_type": "model", "name": "customers", "raw_code": words("from", 20)},
                "model.shop.payments": {"resource_type": "model", "name": "payments", "raw_code": words("join", 20)},
                "seed.shop.countries": {"resource_type": "seed", "name": "countries", "path": "seeds/countries.csv"},
                "seed.shop.currencies": {"resource_type": "seed", "name": "currencies", "path": "seeds/currencies.csv"},
                "operation.shop.start": {"resource_type": "operation", "name": "start", "index": 0},
                "operation.shop.end": {"resource_type": "operation", "name": "end", "index": 1},
            }
        }
    },
)

# dbt's inline shape again, where two titled forms share one constant, as dbt's SingularTest and GenericTest are both
# resource_type `test`: forms of several definitions that share one value of the constant are one type named after the
# value, so the tests of both forms are one unit type, `test`, and Model, with its own constant, is its own type.
SHARED_NODES = Case(
    {
        "shared_nodes.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {
                "nodes": {
                    "type": "object",
                    "additionalProperties": {
                        "anyOf": [
                            {
                                "title": "Model",
                                "type": "object",
                                "required": ["resource_type", "name"],
                                "properties": {
                                    "resource_type": {"const": "model"},
                                    "name": STRING,
                                    "raw_code": STRING,
                                },
                            },
                            {
                                "title": "SingularTest",
                                "type": "object",
                                "required": ["resource_type", "name"],
                                "properties": {
                                    "resource_type": {"const": "test"},
                                    "name": STRING,
                                    "raw_code": STRING,
                                },
                            },
                            {
                                "title": "GenericTest",
                                "type": "object",
                                "required": ["resource_type", "name", "column_name"],
                                "properties": {
                                    "resource_type": {"const": "test"},
                                    "name": STRING,
                                    "column_name": STRING,
                                },
                            },
                        ]
                    },
                }
            },
        }
    },
    "shared_nodes.schema.json",
    {
        "shared_nodes.json": {
            "nodes": {
                "model.shop.orders": {"resource_type": "model", "name": "orders", "raw_code": words("select", 20)},
                "model.shop.customers": {"resource_type": "model", "name": "customers", "raw_code": words("from", 20)},
                "model.shop.payments": {"resource_type": "model", "name": "payments", "raw_code": words("join", 20)},
                "test.shop.assert_positive_total": {
                    "resource_type": "test",
                    "name": "assert_positive_total",
                    "raw_code": words("where", 20),
                },
                "test.shop.assert_no_refund": {
                    "resource_type": "test",
                    "name": "assert_no_refund",
                    "raw_code": words("having", 20),
                },
                "test.shop.not_null_orders_id": {
                    "resource_type": "test",
                    "name": "not_null_orders_id",
                    "column_name": "id",
                },
                "test.shop.unique_orders_id": {
                    "resource_type": "test",
                    "name": "unique_orders_id",
                    "column_name": "id",
                },
            }
        }
    },
)

# Every item is one definition, ticket, whose two unnamed branches are told apart by the constant `kind`.
TICKETS = Case(
    {
        "tickets.schema.json": {
            "$schema": DRAFT_2020_12,
            "type": "object",
            "properties": {"tickets": {"type": "array", "items": {"$ref": "#/$defs/ticket"}}},
            "$defs": {
                "ticket": {
                    "type": "object",
                    "required": ["kind", "title"],
                    "properties": {"kind": {"enum": ["bug", "task"]}, "title": STRING, "body": STRING},
                    "oneOf": [{"properties": {"kind": {"const": "bug"}}}, {"properties": {"kind": {"const": "task"}}}],
                }
            },
        }
    },
    "tickets.schema.json",
    {
        "tickets.json": {
            "tickets": [
                {"kind": "bug", "title": "Crash on save", "body": words("crash", 20)},
                {"kind": "task", "title": "Write the guide", "body": words("guide", 20)},
                {"kind": "bug", "title": "Wrong total", "body": words("total", 20)},
                {"kind": "task", "title": "Tidy the menu", "body": words("menu", 20)},
            ]
        }
    },
)


@pytest.mark.parametrize(
    ("case", "definitions"),
    [
        pytest.param(RECORDS, ["invoice", "visit"], id="list-items"),
        pytest.param(SLOTS, ["invoice", "visit"], id="one-property-deep"),
        pytest.param(NODES, ["model", "seed"], id="dbt-like-node-map"),
        pytest.param(INLINE_NODES, ["hook_node", "model", "seed"], id="dbt-inline-titled-forms"),
        pytest.param(SHARED_NODES, ["model", "test"], id="dbt-inline-forms-sharing-a-constant"),
    ],
)
def test_definitions_told_apart_by_a_constant_get_one_unit_type_each(project, no_hosted_endpoint, case, definitions):
    mapping = load_mapping(derive_case(project, case))
    assert sorted(set(mapping.unit_types) & set(definitions)) == definitions


@pytest.mark.parametrize(
    ("case", "sample", "unit_type", "pointers"),
    [
        pytest.param(RECORDS, "records.json", "visit", ["/records/0", "/records/2", "/records/4"], id="list-visits"),
        pytest.param(
            RECORDS, "records.json", "invoice", ["/records/1", "/records/3", "/records/5"], id="list-invoices"
        ),
        pytest.param(
            SLOTS,
            "slots.json",
            "visit",
            ["/entries/0/resource", "/entries/2/resource", "/entries/4/resource"],
            id="one-deep-visits-rooted-at-the-property",
        ),
        pytest.param(
            SLOTS,
            "slots.json",
            "invoice",
            ["/entries/1/resource", "/entries/3/resource", "/entries/5/resource"],
            id="one-deep-invoices-rooted-at-the-property",
        ),
        pytest.param(
            NODES,
            "nodes.json",
            "model",
            ["/nodes/model.shop.orders", "/nodes/model.shop.customers", "/nodes/model.shop.payments"],
            id="dbt-like-models",
        ),
        pytest.param(
            NODES,
            "nodes.json",
            "seed",
            ["/nodes/seed.shop.countries", "/nodes/seed.shop.currencies"],
            id="dbt-like-seeds",
        ),
        pytest.param(
            INLINE_NODES,
            "inline_nodes.json",
            "model",
            ["/nodes/model.shop.orders", "/nodes/model.shop.customers", "/nodes/model.shop.payments"],
            id="dbt-inline-models",
        ),
        pytest.param(
            INLINE_NODES,
            "inline_nodes.json",
            "seed",
            ["/nodes/seed.shop.countries", "/nodes/seed.shop.currencies"],
            id="dbt-inline-seeds",
        ),
        pytest.param(
            INLINE_NODES,
            "inline_nodes.json",
            "hook_node",
            ["/nodes/operation.shop.start", "/nodes/operation.shop.end"],
            id="dbt-inline-hook-nodes",
        ),
        pytest.param(
            SHARED_NODES,
            "shared_nodes.json",
            "test",
            [
                "/nodes/test.shop.assert_positive_total",
                "/nodes/test.shop.assert_no_refund",
                "/nodes/test.shop.not_null_orders_id",
                "/nodes/test.shop.unique_orders_id",
            ],
            id="dbt-inline-shared-constant-selects-the-nodes-of-both-forms",
        ),
        pytest.param(
            SHARED_NODES,
            "shared_nodes.json",
            "model",
            ["/nodes/model.shop.orders", "/nodes/model.shop.customers", "/nodes/model.shop.payments"],
            id="dbt-inline-shared-constant-other-form-has-its-own-type",
        ),
    ],
)
def test_unit_type_of_a_definition_selects_exactly_its_units(
    project, import_file, no_hosted_endpoint, case, sample, unit_type, pointers
):
    output = derive_case(project, case)
    path = json.loads(output.read_text(encoding="utf-8"))["unit_types"][unit_type]["path"]
    retriever = bind_derived(project, import_file, case, output)(json.dumps(case.samples[sample]))
    assert sorted(retriever.find_pointers(path)) == sorted(pointers)


def test_list_of_one_shared_definition_stays_one_unit_type(project, no_hosted_endpoint):
    mapping = load_mapping(derive_case(project, TICKETS))
    assert sorted(mapping.unit_types) == ["ticket"]


def test_constant_of_a_shared_definition_is_a_closed_filter(project, no_hosted_endpoint):
    mapping = load_mapping(derive_case(project, TICKETS))
    assert "kind" in mapping.filter_keys
