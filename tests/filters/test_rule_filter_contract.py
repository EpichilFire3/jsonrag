"""The filter passes the product package's conformance suite for the filter contract
(.spec/p1-retrieval-build.md, Behaviour 8; ticket criterion 9), and admits by the one constraint
definition the retrievers share (orchestrator ruling R11c: a prefix matches at path-segment boundaries,
an exact match compares type and value, one definition used by the retrievers and by the filter).

The suite, jsonrag.conformance.check_filter, takes a filter, sample queries and sample entries, some
holding a filterable value the others lack, as tests/contracts/test_conformance_suites.py hands it a toy
filter; it returns None on a pass and raises ConformanceError otherwise. The filter under test is built
over the pets document and its segments (conftest.py). The entries are the suite's inputs, not a
statement of the keys the filter files an operation's values under.
"""

import pytest

from jsonrag.conformance import check_filter
from jsonrag.provisional import Constraint, Entry

SAMPLE_ENTRIES = [
    Entry(texts=("list all pets", "GET /pets"), filterable={"method": ("GET",), "path": ("/pets",)}),
    Entry(
        texts=("cancel an authorised payment", "POST {{baseUrl}}/cancels"),
        filterable={"method": ("POST",), "auth": ("bearer",)},
    ),
    Entry(texts=("health check", "GET {{baseUrl}}/health"), filterable={"method": ("GET",)}),
]
SAMPLE_QUERIES = ["GET the pets", "cancel a payment"]

PETS_ENTRIES = [
    Entry(
        texts=("List the animals", "GET /pets"),
        filterable={
            "method": ("GET",),
            "path": ("/pets",),
            "tag": ("pets",),
            "enum": ("available", "pending", "sold"),
        },
    ),
    Entry(
        texts=("Add an animal", "POST /pets"),
        filterable={"method": ("POST",), "path": ("/pets",), "tag": ("pets",)},
    ),
    Entry(
        texts=("List the orders", "GET /store/orders"),
        filterable={
            "method": ("GET",),
            "path": ("/store/orders",),
            "tag": ("store",),
            "enum": ("emea", "apac", "placed", "approved", "delivered"),
        },
    ),
    Entry(texts=("schema:Pet",), filterable={}),
]
PETS_QUERIES = [
    "which operations answer a GET request",
    "anything about the store",
    "which ones are sold",
    "what lives under /store/orders",
    "how many legs does a spider have",
]


@pytest.mark.parametrize(
    ("queries", "entries"),
    [
        pytest.param(SAMPLE_QUERIES, SAMPLE_ENTRIES, id="suite-sample-entries"),
        pytest.param(PETS_QUERIES, PETS_ENTRIES, id="pets-operations"),
    ],
)
def test_rule_filter_passes_the_product_filter_conformance_suite(segment_filter, queries, entries):
    assert check_filter(segment_filter, queries, entries) is None


UNDER_PETS = Constraint(key="path", value="/pets", match="prefix")
REQUIRED_TRUE = Constraint(key="required", value=True, match="exact")
METHOD_GET = Constraint(key="method", value="GET", match="exact")
TAG_STORE = Constraint(key="tag", value="store", match="exact")


@pytest.mark.parametrize(
    ("filterable", "constraints", "expected"),
    [
        pytest.param({"path": ("/pets",)}, [UNDER_PETS], True, id="prefix-admits-the-path-itself"),
        pytest.param({"path": ("/pets/{petId}",)}, [UNDER_PETS], True, id="prefix-admits-a-path-below-it"),
        pytest.param({"path": ("/petstore",)}, [UNDER_PETS], False, id="prefix-matches-whole-path-segments"),
        pytest.param({"required": (1,)}, [REQUIRED_TRUE], False, id="exact-true-is-not-1"),
        pytest.param({"required": (True,)}, [REQUIRED_TRUE], True, id="exact-true-is-true"),
        pytest.param({"tag": ("pets", "store")}, [TAG_STORE], True, id="exact-one-of-several-values"),
        pytest.param(
            {"method": ("GET",), "tag": ("pets",)},
            [METHOD_GET, TAG_STORE],
            False,
            id="every-constraint-must-be-met",
        ),
        pytest.param({"tag": ("store",)}, [METHOD_GET], False, id="missing-key-meets-no-constraint"),
        pytest.param({"method": ("GET",)}, [], True, id="no-constraint-admits"),
    ],
)
def test_rule_filter_admits_by_the_shared_constraint_definition(segment_filter, filterable, constraints, expected):
    assert segment_filter.admits(filterable, constraints) is expected
