"""Hand-written golden fixtures pin the exact unit graph output (.spec/p1-harness-core.md,
requirement 29; ticket criterion 11).

Each expected graph below was derived by hand from its document under golden/: a unit for every
operation, path item, component schema (2.0 definitions included), reusable parameter and reusable
response, plus one spec card at the document root; every leaf (a scalar, or an empty object or
array) of the original document held by exactly one unit, keyed by its path relative to the unit
root, in `filterable` when its nearest object key is one of the adapter's filterable keys, in `text`
when it is an embeddable key, in `other` otherwise, and as a `ref` edge, whose path is the `$ref`
member's, when it is a `$ref`; path-level parameters inherited by their operations; parent and child
edges with no path, reference or cycle; cycle flags on the edges of a reference cycle; diagnostics
with their code, severity, document and pointer.

Display names: an operation is "<METHOD> <path>", a path item its path, a schema, parameter or
response "<kind>:<component name>", the spec card the document's info.title. Every record of a JSON
document has a null position.

The comparison is exact on every field except a diagnostic's free-text message. A record's size is
derived here, independently of the adapter, as the o200k_base count of the unit's own content in
minified JSON: its subtree with each child unit cut out (conftest.own_content). Lists whose order the
spec does not state (units, children, edges, inherited values, diagnostics) are compared sorted.
"""

import json

import pytest

from jsonrag.contracts import Diagnostic, Edge, UnitGraph, UnitRecord
from jsonrag.openapi import OpenApiAdapter

SHA_2_0 = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
SHA_3_0 = "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
SHA_3_1 = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
SHA_CYCLIC = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
SHA_DANGLING = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def sort_key(item):
    return json.dumps(item, sort_keys=True)


def canonical(graph):
    """The graph with every list whose order the spec leaves open sorted."""
    units = [
        {
            **record,
            "children": sorted(record["children"]),
            "inherited": sorted(record["inherited"], key=sort_key),
            "edges": sorted(record["edges"], key=sort_key),
        }
        for record in graph["units"]
    ]
    return {
        **graph,
        "units": sorted(units, key=lambda record: record["id"]),
        "diagnostics": sorted(graph["diagnostics"], key=sort_key),
    }


def without_messages(dumped):
    """A dumped graph with each diagnostic's free-text message left out."""
    return {
        **dumped,
        "diagnostics": [
            {field: value for field, value in diagnostic.items() if field != "message"}
            for diagnostic in dumped["diagnostics"]
        ],
    }


def committed(expected, document, read_version, graph_properties):
    """The expected graph with each contract's declared schema_version, and each record's size derived
    from its document."""
    return {
        "schema_version": read_version(UnitGraph),
        **expected,
        "units": [
            {
                "schema_version": read_version(UnitRecord),
                **record,
                "edges": [{"schema_version": read_version(Edge), **edge} for edge in record["edges"]],
                "size": graph_properties.minified_token_count(
                    graph_properties.own_content(
                        document,
                        graph_properties.pointer_of(record["id"]),
                        [graph_properties.pointer_of(child) for child in record["children"]],
                    )
                ),
            }
            for record in expected["units"]
        ],
        "diagnostics": [
            {"schema_version": read_version(Diagnostic), **diagnostic} for diagnostic in expected["diagnostics"]
        ],
    }


# Builders of expected literals. They copy their arguments into the contract's shape and derive
# nothing.


def parent_edge(source, target):
    return {"type": "parent", "source": source, "path": None, "reference": None, "target": target, "cycle": None}


def child_edge(source, target):
    return {"type": "child", "source": source, "path": None, "reference": None, "target": target, "cycle": None}


def ref_edge(source, target, path, reference, cycle=None):
    return {"type": "ref", "source": source, "path": path, "reference": reference, "target": target, "cycle": cycle}


def inherited(source, path, leaf_class, value):
    return {"source": source, "path": path, "leaf_class": leaf_class, "value": value}


def diagnostic(code, severity, document, pointer):
    return {"code": code, "severity": severity, "document": document, "pointer": pointer}


def unit(
    unit_id,
    unit_type,
    display_name,
    version,
    parent,
    *,
    edges,
    children=(),
    filterable=None,
    text=None,
    other=None,
    inherited_values=(),
):
    return {
        "id": unit_id,
        "type": unit_type,
        "display_name": display_name,
        "version": version,
        "parent": parent,
        "children": list(children),
        "filterable": filterable or {},
        "text": text or {},
        "other": other or {},
        "inherited": list(inherited_values),
        "edges": list(edges),
        "position": None,
    }


# Petstore-shaped 2.0: definitions, top-level parameters and responses, a body parameter and
# consumes, all read natively with pointers into the 2.0 document.

U2 = "petstore-2.0.json"
ROOT_2 = U2 + "#"
PETS_2 = U2 + "#/paths/~1pets"
LIST_2 = PETS_2 + "/get"
CREATE_2 = PETS_2 + "/post"
PET_ID_2 = U2 + "#/paths/~1pets~1{petId}"
SHOW_2 = PET_ID_2 + "/get"
LIMIT_2 = U2 + "#/parameters/Limit"
NOT_FOUND_2 = U2 + "#/responses/NotFound"
PET_2 = U2 + "#/definitions/Pet"

EXPECTED_2_0 = {
    "document": U2,
    "sha256": SHA_2_0,
    "units": [
        unit(
            ROOT_2,
            "spec_card",
            "Petstore",
            "2.0",
            None,
            children=(PETS_2, PET_ID_2, LIMIT_2, NOT_FOUND_2, PET_2),
            text={"/info/title": "Petstore"},
            other={
                "/swagger": "2.0",
                "/info/version": "1.0.0",
                "/host": "petstore.example.test",
                "/basePath": "/v1",
                "/schemes/0": "https",
                "/consumes/0": "application/json",
                "/produces/0": "application/json",
            },
            edges=(
                child_edge(ROOT_2, PETS_2),
                child_edge(ROOT_2, PET_ID_2),
                child_edge(ROOT_2, LIMIT_2),
                child_edge(ROOT_2, NOT_FOUND_2),
                child_edge(ROOT_2, PET_2),
            ),
        ),
        unit(
            PETS_2,
            "path_item",
            "/pets",
            "2.0",
            ROOT_2,
            children=(LIST_2, CREATE_2),
            edges=(parent_edge(PETS_2, ROOT_2), child_edge(PETS_2, LIST_2), child_edge(PETS_2, CREATE_2)),
        ),
        unit(
            LIST_2,
            "operation",
            "GET /pets",
            "2.0",
            PETS_2,
            filterable={"/operationId": "listPets", "/tags/0": "pets", "/responses/200/schema/type": "array"},
            text={"/summary": "List all pets", "/responses/200/description": "A list of pets"},
            edges=(
                parent_edge(LIST_2, PETS_2),
                ref_edge(LIST_2, LIMIT_2, "/parameters/0/$ref", "#/parameters/Limit"),
                ref_edge(LIST_2, PET_2, "/responses/200/schema/items/$ref", "#/definitions/Pet"),
            ),
        ),
        unit(
            CREATE_2,
            "operation",
            "POST /pets",
            "2.0",
            PETS_2,
            filterable={"/operationId": "createPet", "/parameters/0/in": "body", "/parameters/0/required": True},
            text={"/summary": "Create a pet", "/responses/201/description": "Created"},
            other={"/consumes/0": "application/json", "/parameters/0/name": "pet"},
            edges=(
                parent_edge(CREATE_2, PETS_2),
                ref_edge(CREATE_2, PET_2, "/parameters/0/schema/$ref", "#/definitions/Pet"),
            ),
        ),
        unit(
            PET_ID_2,
            "path_item",
            "/pets/{petId}",
            "2.0",
            ROOT_2,
            children=(SHOW_2,),
            filterable={"/parameters/0/in": "path", "/parameters/0/required": True, "/parameters/0/type": "string"},
            other={"/parameters/0/name": "petId"},
            edges=(parent_edge(PET_ID_2, ROOT_2), child_edge(PET_ID_2, SHOW_2)),
        ),
        unit(
            SHOW_2,
            "operation",
            "GET /pets/{petId}",
            "2.0",
            PET_ID_2,
            filterable={"/operationId": "showPetById"},
            text={"/summary": "Info for a specific pet", "/responses/200/description": "The pet"},
            inherited_values=(
                inherited(PET_ID_2, "/parameters/0/name", "V", "petId"),
                inherited(PET_ID_2, "/parameters/0/in", "F", "path"),
                inherited(PET_ID_2, "/parameters/0/required", "F", True),
                inherited(PET_ID_2, "/parameters/0/type", "F", "string"),
            ),
            edges=(
                parent_edge(SHOW_2, PET_ID_2),
                ref_edge(SHOW_2, PET_2, "/responses/200/schema/$ref", "#/definitions/Pet"),
                ref_edge(SHOW_2, NOT_FOUND_2, "/responses/404/$ref", "#/responses/NotFound"),
            ),
        ),
        unit(
            LIMIT_2,
            "parameter",
            "parameter:Limit",
            "2.0",
            ROOT_2,
            filterable={"/in": "query", "/required": False, "/type": "integer"},
            other={"/name": "limit", "/maximum": 100},
            edges=(parent_edge(LIMIT_2, ROOT_2),),
        ),
        unit(
            NOT_FOUND_2,
            "response",
            "response:NotFound",
            "2.0",
            ROOT_2,
            text={"/description": "Pet not found"},
            edges=(parent_edge(NOT_FOUND_2, ROOT_2),),
        ),
        unit(
            PET_2,
            "schema",
            "schema:Pet",
            "2.0",
            ROOT_2,
            filterable={
                "/type": "object",
                "/required/0": "id",
                "/required/1": "name",
                "/properties/id/type": "integer",
                "/properties/id/format": "int64",
                "/properties/name/type": "string",
            },
            edges=(parent_edge(PET_2, ROOT_2),),
        ),
    ],
    "diagnostics": [],
}


# Petstore-shaped 3.0: one operation declaring `security: []`, one response with `schema: {}`,
# reusable components of each role, and a path-level parameter.

U3 = "petstore-3.0.json"
ROOT_3 = U3 + "#"
PETS_3 = U3 + "#/paths/~1pets"
LIST_3 = PETS_3 + "/get"
CREATE_3 = PETS_3 + "/post"
PET_ID_3 = U3 + "#/paths/~1pets~1{petId}"
SHOW_3 = PET_ID_3 + "/get"
PET_3 = U3 + "#/components/schemas/Pet"
LIMIT_3 = U3 + "#/components/parameters/Limit"
NOT_FOUND_3 = U3 + "#/components/responses/NotFound"

EXPECTED_3_0 = {
    "document": U3,
    "sha256": SHA_3_0,
    "units": [
        unit(
            ROOT_3,
            "spec_card",
            "Petstore",
            "3.0.3",
            None,
            children=(PETS_3, PET_ID_3, PET_3, LIMIT_3, NOT_FOUND_3),
            filterable={
                "/components/securitySchemes/api_key/type": "apiKey",
                "/components/securitySchemes/api_key/in": "header",
            },
            text={"/info/title": "Petstore"},
            other={
                "/openapi": "3.0.3",
                "/info/version": "1.0.0",
                "/servers/0/url": "https://petstore.example.test/v1",
                "/security/0/api_key": [],
                "/components/securitySchemes/api_key/name": "X-API-Key",
            },
            edges=(
                child_edge(ROOT_3, PETS_3),
                child_edge(ROOT_3, PET_ID_3),
                child_edge(ROOT_3, PET_3),
                child_edge(ROOT_3, LIMIT_3),
                child_edge(ROOT_3, NOT_FOUND_3),
            ),
        ),
        unit(
            PETS_3,
            "path_item",
            "/pets",
            "3.0.3",
            ROOT_3,
            children=(LIST_3, CREATE_3),
            edges=(parent_edge(PETS_3, ROOT_3), child_edge(PETS_3, LIST_3), child_edge(PETS_3, CREATE_3)),
        ),
        unit(
            LIST_3,
            "operation",
            "GET /pets",
            "3.0.3",
            PETS_3,
            filterable={
                "/operationId": "listPets",
                "/tags/0": "pets",
                "/responses/200/content/application~1json/schema/type": "array",
            },
            text={"/summary": "List all pets", "/responses/200/description": "A list of pets"},
            edges=(
                parent_edge(LIST_3, PETS_3),
                ref_edge(LIST_3, LIMIT_3, "/parameters/0/$ref", "#/components/parameters/Limit"),
                ref_edge(
                    LIST_3,
                    PET_3,
                    "/responses/200/content/application~1json/schema/items/$ref",
                    "#/components/schemas/Pet",
                ),
            ),
        ),
        unit(
            CREATE_3,
            "operation",
            "POST /pets",
            "3.0.3",
            PETS_3,
            filterable={"/operationId": "createPet", "/tags/0": "pets", "/requestBody/required": True},
            text={"/summary": "Create a pet", "/responses/201/description": "Created"},
            edges=(
                parent_edge(CREATE_3, PETS_3),
                ref_edge(
                    CREATE_3,
                    PET_3,
                    "/requestBody/content/application~1json/schema/$ref",
                    "#/components/schemas/Pet",
                ),
            ),
        ),
        unit(
            PET_ID_3,
            "path_item",
            "/pets/{petId}",
            "3.0.3",
            ROOT_3,
            children=(SHOW_3,),
            filterable={
                "/parameters/0/in": "path",
                "/parameters/0/required": True,
                "/parameters/0/schema/type": "string",
            },
            other={"/parameters/0/name": "petId"},
            edges=(parent_edge(PET_ID_3, ROOT_3), child_edge(PET_ID_3, SHOW_3)),
        ),
        unit(
            SHOW_3,
            "operation",
            "GET /pets/{petId}",
            "3.0.3",
            PET_ID_3,
            filterable={"/operationId": "showPetById"},
            text={"/summary": "Info for a specific pet", "/responses/200/description": "The pet"},
            other={"/security": [], "/responses/200/content/application~1json/schema": {}},
            inherited_values=(
                inherited(PET_ID_3, "/parameters/0/name", "V", "petId"),
                inherited(PET_ID_3, "/parameters/0/in", "F", "path"),
                inherited(PET_ID_3, "/parameters/0/required", "F", True),
                inherited(PET_ID_3, "/parameters/0/schema/type", "F", "string"),
            ),
            edges=(
                parent_edge(SHOW_3, PET_ID_3),
                ref_edge(SHOW_3, NOT_FOUND_3, "/responses/404/$ref", "#/components/responses/NotFound"),
            ),
        ),
        unit(
            PET_3,
            "schema",
            "schema:Pet",
            "3.0.3",
            ROOT_3,
            filterable={
                "/type": "object",
                "/required/0": "id",
                "/required/1": "name",
                "/properties/id/type": "integer",
                "/properties/id/format": "int64",
                "/properties/name/type": "string",
                "/properties/tag/type": "string",
            },
            edges=(parent_edge(PET_3, ROOT_3),),
        ),
        unit(
            LIMIT_3,
            "parameter",
            "parameter:Limit",
            "3.0.3",
            ROOT_3,
            filterable={"/in": "query", "/required": False, "/schema/type": "integer"},
            other={"/name": "limit", "/schema/maximum": 100},
            edges=(parent_edge(LIMIT_3, ROOT_3),),
        ),
        unit(
            NOT_FOUND_3,
            "response",
            "response:NotFound",
            "3.0.3",
            ROOT_3,
            text={"/description": "Pet not found"},
            edges=(parent_edge(NOT_FOUND_3, ROOT_3),),
        ),
    ],
    "diagnostics": [],
}


# 3.1 with type arrays: each member of a type array is a leaf of its own, and zero is a value.

U31 = "pets-3.1.json"
ROOT_31 = U31 + "#"
PET_ID_31 = U31 + "#/paths/~1pets~1{petId}"
GET_PET_31 = PET_ID_31 + "/get"
PET_31 = U31 + "#/components/schemas/Pet"

EXPECTED_3_1 = {
    "document": U31,
    "sha256": SHA_3_1,
    "units": [
        unit(
            ROOT_31,
            "spec_card",
            "Pet registry",
            "3.1.0",
            None,
            children=(PET_ID_31, PET_31),
            text={"/info/title": "Pet registry", "/info/summary": "Registered pets"},
            other={"/openapi": "3.1.0", "/info/version": "2.0.0"},
            edges=(child_edge(ROOT_31, PET_ID_31), child_edge(ROOT_31, PET_31)),
        ),
        unit(
            PET_ID_31,
            "path_item",
            "/pets/{petId}",
            "3.1.0",
            ROOT_31,
            children=(GET_PET_31,),
            edges=(parent_edge(PET_ID_31, ROOT_31), child_edge(PET_ID_31, GET_PET_31)),
        ),
        unit(
            GET_PET_31,
            "operation",
            "GET /pets/{petId}",
            "3.1.0",
            PET_ID_31,
            filterable={
                "/operationId": "getPet",
                "/parameters/0/in": "path",
                "/parameters/0/required": True,
                "/parameters/0/schema/type/0": "string",
                "/parameters/0/schema/type/1": "integer",
            },
            text={"/summary": "Get a pet", "/responses/200/description": "The pet"},
            other={"/parameters/0/name": "petId"},
            edges=(
                parent_edge(GET_PET_31, PET_ID_31),
                ref_edge(
                    GET_PET_31,
                    PET_31,
                    "/responses/200/content/application~1json/schema/$ref",
                    "#/components/schemas/Pet",
                ),
            ),
        ),
        unit(
            PET_31,
            "schema",
            "schema:Pet",
            "3.1.0",
            ROOT_31,
            filterable={
                "/type": "object",
                "/required/0": "name",
                "/properties/name/type": "string",
                "/properties/nickname/type/0": "string",
                "/properties/nickname/type/1": "null",
                "/properties/weight/type/0": "number",
                "/properties/weight/type/1": "null",
            },
            other={"/properties/weight/minimum": 0},
            edges=(parent_edge(PET_31, ROOT_31),),
        ),
    ],
    "diagnostics": [],
}


# Stripe-style cyclic subset: one cycle customer -> source -> charge -> account -> customer, whose
# edges run through an array's items, an anyOf branch, a required property and an optional property;
# two references outside the cycle. The cycle is reported once, at the `$ref` of its member that comes
# first in the document (customer's).

UC = "stripe-cyclic.json"
ROOT_C = UC + "#"
CUSTOMER_PATH_C = UC + "#/paths/~1v1~1customers~1{customer}"
GET_CUSTOMER_C = CUSTOMER_PATH_C + "/get"
CUSTOMER_C = UC + "#/components/schemas/customer"
SOURCE_C = UC + "#/components/schemas/source"
CHARGE_C = UC + "#/components/schemas/charge"
ACCOUNT_C = UC + "#/components/schemas/account"
AMOUNT_C = UC + "#/components/schemas/amount"

EXPECTED_CYCLIC = {
    "document": UC,
    "sha256": SHA_CYCLIC,
    "units": [
        unit(
            ROOT_C,
            "spec_card",
            "Stripe-style cyclic subset",
            "3.0.0",
            None,
            children=(CUSTOMER_PATH_C, CUSTOMER_C, SOURCE_C, CHARGE_C, ACCOUNT_C, AMOUNT_C),
            text={"/info/title": "Stripe-style cyclic subset"},
            other={"/openapi": "3.0.0", "/info/version": "2024-01-01"},
            edges=(
                child_edge(ROOT_C, CUSTOMER_PATH_C),
                child_edge(ROOT_C, CUSTOMER_C),
                child_edge(ROOT_C, SOURCE_C),
                child_edge(ROOT_C, CHARGE_C),
                child_edge(ROOT_C, ACCOUNT_C),
                child_edge(ROOT_C, AMOUNT_C),
            ),
        ),
        unit(
            CUSTOMER_PATH_C,
            "path_item",
            "/v1/customers/{customer}",
            "3.0.0",
            ROOT_C,
            children=(GET_CUSTOMER_C,),
            edges=(parent_edge(CUSTOMER_PATH_C, ROOT_C), child_edge(CUSTOMER_PATH_C, GET_CUSTOMER_C)),
        ),
        unit(
            GET_CUSTOMER_C,
            "operation",
            "GET /v1/customers/{customer}",
            "3.0.0",
            CUSTOMER_PATH_C,
            filterable={"/operationId": "GetCustomersCustomer"},
            text={"/responses/200/description": "Successful response."},
            edges=(
                parent_edge(GET_CUSTOMER_C, CUSTOMER_PATH_C),
                ref_edge(
                    GET_CUSTOMER_C,
                    CUSTOMER_C,
                    "/responses/200/content/application~1json/schema/$ref",
                    "#/components/schemas/customer",
                ),
            ),
        ),
        unit(
            CUSTOMER_C,
            "schema",
            "schema:customer",
            "3.0.0",
            ROOT_C,
            filterable={"/type": "object", "/required/0": "sources", "/properties/sources/type": "array"},
            edges=(
                parent_edge(CUSTOMER_C, ROOT_C),
                ref_edge(
                    CUSTOMER_C,
                    SOURCE_C,
                    "/properties/sources/items/$ref",
                    "#/components/schemas/source",
                    cycle=["array"],
                ),
            ),
        ),
        unit(
            SOURCE_C,
            "schema",
            "schema:source",
            "3.0.0",
            ROOT_C,
            filterable={"/type": "object", "/required/0": "charge", "/properties/charge/anyOf/0/type": "string"},
            other={"/properties/charge/anyOf/0/maxLength": 5000},
            edges=(
                parent_edge(SOURCE_C, ROOT_C),
                ref_edge(
                    SOURCE_C,
                    CHARGE_C,
                    "/properties/charge/anyOf/1/$ref",
                    "#/components/schemas/charge",
                    cycle=["polymorphic"],
                ),
            ),
        ),
        unit(
            CHARGE_C,
            "schema",
            "schema:charge",
            "3.0.0",
            ROOT_C,
            filterable={"/type": "object", "/required/0": "account"},
            edges=(
                parent_edge(CHARGE_C, ROOT_C),
                ref_edge(
                    CHARGE_C,
                    ACCOUNT_C,
                    "/properties/account/$ref",
                    "#/components/schemas/account",
                    cycle=["required_only"],
                ),
                ref_edge(CHARGE_C, AMOUNT_C, "/properties/amount/$ref", "#/components/schemas/amount"),
            ),
        ),
        unit(
            ACCOUNT_C,
            "schema",
            "schema:account",
            "3.0.0",
            ROOT_C,
            filterable={"/type": "object"},
            edges=(
                parent_edge(ACCOUNT_C, ROOT_C),
                ref_edge(
                    ACCOUNT_C,
                    CUSTOMER_C,
                    "/properties/customer/$ref",
                    "#/components/schemas/customer",
                    cycle=[],
                ),
            ),
        ),
        unit(
            AMOUNT_C,
            "schema",
            "schema:amount",
            "3.0.0",
            ROOT_C,
            filterable={"/type": "integer"},
            edges=(parent_edge(AMOUNT_C, ROOT_C),),
        ),
    ],
    "diagnostics": [
        diagnostic("ref.cycle", "info", UC, "/components/schemas/customer/properties/sources/items/$ref"),
    ],
}


# A dangling reference: the request body names a schema the document lacks; the rest of the graph
# is still produced.

UD = "dangling-ref.json"
ROOT_D = UD + "#"
ORDERS_D = UD + "#/paths/~1orders"
LIST_ORDERS_D = ORDERS_D + "/get"
CREATE_ORDER_D = ORDERS_D + "/post"
ORDER_D = UD + "#/components/schemas/Order"

EXPECTED_DANGLING = {
    "document": UD,
    "sha256": SHA_DANGLING,
    "units": [
        unit(
            ROOT_D,
            "spec_card",
            "Orders",
            "3.0.3",
            None,
            children=(ORDERS_D, ORDER_D),
            text={"/info/title": "Orders"},
            other={"/openapi": "3.0.3", "/info/version": "1.0.0"},
            edges=(child_edge(ROOT_D, ORDERS_D), child_edge(ROOT_D, ORDER_D)),
        ),
        unit(
            ORDERS_D,
            "path_item",
            "/orders",
            "3.0.3",
            ROOT_D,
            children=(LIST_ORDERS_D, CREATE_ORDER_D),
            edges=(
                parent_edge(ORDERS_D, ROOT_D),
                child_edge(ORDERS_D, LIST_ORDERS_D),
                child_edge(ORDERS_D, CREATE_ORDER_D),
            ),
        ),
        unit(
            LIST_ORDERS_D,
            "operation",
            "GET /orders",
            "3.0.3",
            ORDERS_D,
            filterable={
                "/operationId": "listOrders",
                "/responses/200/content/application~1json/schema/type": "array",
            },
            text={"/responses/200/description": "Orders"},
            edges=(
                parent_edge(LIST_ORDERS_D, ORDERS_D),
                ref_edge(
                    LIST_ORDERS_D,
                    ORDER_D,
                    "/responses/200/content/application~1json/schema/items/$ref",
                    "#/components/schemas/Order",
                ),
            ),
        ),
        unit(
            CREATE_ORDER_D,
            "operation",
            "POST /orders",
            "3.0.3",
            ORDERS_D,
            filterable={"/operationId": "createOrder"},
            text={"/responses/201/description": "Created"},
            edges=(
                parent_edge(CREATE_ORDER_D, ORDERS_D),
                ref_edge(
                    CREATE_ORDER_D,
                    None,
                    "/requestBody/content/application~1json/schema/$ref",
                    "#/components/schemas/OrderInput",
                ),
            ),
        ),
        unit(
            ORDER_D,
            "schema",
            "schema:Order",
            "3.0.3",
            ROOT_D,
            filterable={"/type": "object", "/properties/id/type": "string"},
            edges=(parent_edge(ORDER_D, ROOT_D),),
        ),
    ],
    "diagnostics": [
        diagnostic(
            "ref.dangling",
            "warning",
            UD,
            "/paths/~1orders/post/requestBody/content/application~1json/schema/$ref",
        ),
    ],
}


@pytest.mark.parametrize(
    ("name", "sha256", "expected"),
    [
        pytest.param(U2, SHA_2_0, EXPECTED_2_0, id="petstore-2.0"),
        pytest.param(U3, SHA_3_0, EXPECTED_3_0, id="petstore-3.0"),
        pytest.param(U31, SHA_3_1, EXPECTED_3_1, id="pets-3.1"),
        pytest.param(UC, SHA_CYCLIC, EXPECTED_CYCLIC, id="stripe-cyclic"),
        pytest.param(UD, SHA_DANGLING, EXPECTED_DANGLING, id="dangling-ref"),
    ],
)
def test_golden_fixture_builds_its_committed_expected_graph(
    name, sha256, expected, golden_document, read_version, graph_properties
):
    graph = OpenApiAdapter().build(golden_document(name), name, sha256)
    assert canonical(without_messages(graph.model_dump(mode="json"))) == canonical(
        committed(expected, golden_document(name), read_version, graph_properties)
    )
