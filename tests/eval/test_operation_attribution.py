"""The scorer alone maps covered pointers to operations: a pointer attributes to operation X only when it
lies inside X's own subtree, /paths/<path>/<method>. A pointer under /components (Swagger 2.0:
/definitions, /parameters, /responses) attributes to no operation, however many operations reference it,
and so does a pointer under /paths/<path>/parameters (.spec/p1-harness-core.md, requirement 20; ticket
criteria 1 and 2). The hits are hand-built, including a window straddling two operations (requirement 31).

An operation is identified by (document file, METHOD, path) (requirement 21). Every hit here comes from
the operation's own file, so only the pointers decide.
"""

import pytest

from jsonrag.contracts import Hit
from jsonrag_eval.queries import Operation
from jsonrag_eval.scoring import counts_for

ALERTS = "alerts.json"
ALERT = "/paths/~1alerts~1{id}"

LIST_ALERTS = Operation(ALERTS, "GET", "/alerts")
RAISE_ALERT = Operation(ALERTS, "POST", "/alerts")
SHOW_ALERT = Operation(ALERTS, "GET", "/alerts/{id}")
DELETE_ALERT = Operation(ALERTS, "DELETE", "/alerts/{id}")
REPLACE_ALERT = Operation(ALERTS, "PUT", "/alerts/{id}")


def hand_built_hit(*pointers):
    """A hit from the alerts document covering exactly the pointers given."""
    return Hit(document=ALERTS, pointers=pointers, text="hand-built hit")


@pytest.mark.parametrize(
    "operation",
    [
        pytest.param(LIST_ALERTS, id="GET-alerts"),
        pytest.param(RAISE_ALERT, id="POST-alerts"),
        pytest.param(SHOW_ALERT, id="GET-alert-by-id"),
        pytest.param(DELETE_ALERT, id="DELETE-alert-by-id"),
        pytest.param(REPLACE_ALERT, id="PUT-alert-by-id"),
    ],
)
def test_hit_under_a_component_every_operation_references_counts_for_no_operation(operation):
    hit = hand_built_hit("/components/schemas/Error/properties/code", "/components/schemas/Error/properties/message")
    assert counts_for(hit, operation) is False


@pytest.mark.parametrize(
    "pointer",
    [
        pytest.param("/components/schemas/Error", id="openapi-3-component-schema"),
        pytest.param("/components/parameters/Tenant", id="openapi-3-component-parameter"),
        pytest.param("/components/responses/NotFound", id="openapi-3-component-response"),
        pytest.param("/definitions/Error", id="swagger-2-definition"),
        pytest.param("/parameters/tenant", id="swagger-2-shared-parameter"),
        pytest.param("/responses/NotFound", id="swagger-2-shared-response"),
        pytest.param("/paths/~1alerts/parameters/0/name", id="path-item-parameter"),
        pytest.param("/paths/~1alerts/summary", id="path-item-summary"),
        pytest.param("/info/title", id="document-info"),
        pytest.param("/paths/~1alerts/post/summary", id="another-method-of-the-same-path"),
        pytest.param("/paths/~1alerts~1{id}/get/summary", id="longer-path-sharing-the-prefix"),
    ],
)
def test_pointer_outside_every_operation_subtree_counts_for_no_operation(pointer):
    assert counts_for(hand_built_hit(pointer), LIST_ALERTS) is False


@pytest.mark.parametrize(
    ("pointers", "operation"),
    [
        pytest.param(("/paths/~1alerts/get",), LIST_ALERTS, id="the-operation-itself"),
        pytest.param(
            ("/paths/~1alerts/get/responses/200/description",),
            LIST_ALERTS,
            id="a-leaf-deep-in-the-operation",
        ),
        pytest.param(
            ("/components/schemas/Error", "/paths/~1alerts/get/summary"),
            LIST_ALERTS,
            id="one-pointer-inside-beside-a-component",
        ),
        pytest.param(("/paths/~1alerts/post/requestBody/required",), RAISE_ALERT, id="post-method"),
        pytest.param((f"{ALERT}/get/operationId",), SHOW_ALERT, id="path-template-in-braces"),
        pytest.param(
            ("/paths/~1home~1~0user/get",),
            Operation(ALERTS, "GET", "/home/~user"),
            id="tilde-in-the-path",
        ),
    ],
)
def test_pointer_inside_the_operation_subtree_counts_for_it(pointers, operation):
    assert counts_for(hand_built_hit(*pointers), operation) is True


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        pytest.param(DELETE_ALERT, True, id="operation-whose-end-it-covers"),
        pytest.param(SHOW_ALERT, True, id="operation-whose-start-it-covers"),
        pytest.param(REPLACE_ALERT, False, id="third-operation-of-the-same-path-item"),
        pytest.param(LIST_ALERTS, False, id="operation-of-another-path-item"),
    ],
)
def test_straddling_window_counts_for_exactly_the_two_operations_it_spans(operation, expected):
    window = hand_built_hit(f"{ALERT}/delete/responses/204/description", f"{ALERT}/get/operationId")
    assert counts_for(window, operation) is expected


@pytest.mark.parametrize(
    "operation",
    [
        pytest.param(SHOW_ALERT, id="GET-alert-by-id"),
        pytest.param(DELETE_ALERT, id="DELETE-alert-by-id"),
        pytest.param(REPLACE_ALERT, id="PUT-alert-by-id"),
    ],
)
def test_pointer_under_path_item_parameters_counts_for_no_operation_of_that_path_item(operation):
    assert counts_for(hand_built_hit(f"{ALERT}/parameters/0"), operation) is False
