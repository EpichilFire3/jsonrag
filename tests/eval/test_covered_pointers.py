"""The shared locator helpers compute the minimal set of JSON Pointers a hit's content covers, for every
producer: an offset index over minified text for windows, key paths for recursive-json chunks, and member
units for segments. The set is the minimal one, not the deepest node containing the content
(.spec/p1-harness-core.md, requirement 19; ticket criterion 6).

The alerts document has its keys sorted at every level, so its minified text lists the leaves in the
same order whether or not the minifier sorts keys. Every window starts and ends inside a string value,
so it touches the same leaves whether a leaf's span holds its key or only its value. Every expected
pointer is a leaf, or a node with two or more children, whose parent is not wholly covered, so each case
has exactly one minimal set.
"""

import pytest

from jsonrag.contracts import Segment, UnitGraph
from jsonrag_eval.locators import MinifiedText, SegmentLocator, locate_chunk

ALERT = "/paths/~1alerts~1{id}"
ERROR_PROPERTIES = "/components/schemas/Error/properties"

ALERTS_DOCUMENT = {
    "components": {
        "schemas": {
            "Error": {
                "properties": {
                    "code": {"format": "int32", "type": "integer"},
                    "message": {"type": "string", "x-max-length": 200},
                },
                "type": "object",
            },
        },
    },
    "info": {"title": "Alert service", "version": "1.0.0", "x-a~b/c": "tilde and slash"},
    "openapi": "3.0.3",
    "paths": {
        "/alerts/{id}": {
            "delete": {"operationId": "deleteAlert", "summary": "Delete one alert"},
            "get": {"operationId": "getAlert", "security": [], "summary": "Show one alert"},
            "parameters": [
                {"description": "Alert number", "in": "path", "name": "id"},
                {"description": "Tenant header", "in": "header", "name": "X-Tenant"},
            ],
            "put": {"operationId": "replaceAlert", "summary": "Replace one alert"},
        },
    },
}


def cut(text, first, last):
    """The window of text from the first character of `first` to the last character of the next `last`."""
    start = text.index(first)
    return start, text.index(last, start) + len(last)


@pytest.mark.parametrize(
    ("first", "last", "expected"),
    [
        pytest.param(
            "lete one alert",
            "getA",
            [f"{ALERT}/delete/summary", f"{ALERT}/get/operationId"],
            id="straddles-two-operations",
        ),
        pytest.param("deleteAlert", "Delete one alert", [f"{ALERT}/delete"], id="whole-operation"),
        pytest.param("how one", "how one", [f"{ALERT}/get/summary"], id="inside-one-leaf"),
        pytest.param("[]", "[]", [f"{ALERT}/get/security"], id="empty-container-leaf"),
        pytest.param("Alert number", "Alert number", [f"{ALERT}/parameters/0/description"], id="member-of-a-list"),
        pytest.param(
            "Alert number",
            "Tenant h",
            [f"{ALERT}/parameters/0", f"{ALERT}/parameters/1/description"],
            id="whole-list-member-beside-part-of-the-next",
        ),
        pytest.param(
            "int32",
            "str",
            [f"{ERROR_PROPERTIES}/code", f"{ERROR_PROPERTIES}/message/type"],
            id="whole-node-beside-part-of-its-sibling",
        ),
        pytest.param("tilde and slash", "tilde and slash", ["/info/x-a~0b~1c"], id="key-with-tilde-and-slash"),
    ],
)
def test_window_over_minified_text_covers_the_minimal_pointers_of_the_leaves_it_touches(first, last, expected):
    minified = MinifiedText(ALERTS_DOCUMENT)
    start, end = cut(minified.text, first, last)
    assert sorted(minified.locate(start, end)) == sorted(expected)


@pytest.mark.parametrize(
    ("chunk", "expected"),
    [
        pytest.param(
            {"paths": {"/alerts/{id}": {"get": {"summary": "Show one alert"}}}},
            [f"{ALERT}/get/summary"],
            id="one-leaf",
        ),
        pytest.param(
            {
                "paths": {
                    "/alerts/{id}": {
                        "delete": {"summary": "Delete one alert"},
                        "get": {"operationId": "getAlert"},
                    }
                }
            },
            [f"{ALERT}/delete/summary", f"{ALERT}/get/operationId"],
            id="parts-of-two-operations",
        ),
        pytest.param(
            {"paths": {"/alerts/{id}": {"delete": {"operationId": "deleteAlert", "summary": "Delete one alert"}}}},
            [f"{ALERT}/delete"],
            id="whole-operation",
        ),
        pytest.param(
            {"paths": {"/alerts/{id}": {"parameters": {"1": {"name": "X-Tenant"}}}}},
            [f"{ALERT}/parameters/1/name"],
            id="one-member-of-a-list-keyed-by-index",
        ),
        pytest.param(
            {
                "paths": {
                    "/alerts/{id}": {
                        "parameters": {
                            "0": {"description": "Alert number", "in": "path", "name": "id"},
                            "1": {"description": "Tenant header", "in": "header", "name": "X-Tenant"},
                        }
                    }
                }
            },
            [f"{ALERT}/parameters"],
            id="whole-list-keyed-by-index",
        ),
        pytest.param(
            {
                "components": {
                    "schemas": {
                        "Error": {
                            "properties": {
                                "code": {"format": "int32", "type": "integer"},
                                "message": {"type": "string"},
                            }
                        }
                    }
                }
            },
            [f"{ERROR_PROPERTIES}/code", f"{ERROR_PROPERTIES}/message/type"],
            id="whole-node-beside-part-of-its-sibling",
        ),
        pytest.param(
            {"info": {"x-a~b/c": "tilde and slash"}},
            ["/info/x-a~0b~1c"],
            id="key-with-tilde-and-slash",
        ),
    ],
)
def test_recursive_json_chunk_covers_the_minimal_pointers_of_its_key_paths(chunk, expected):
    assert sorted(locate_chunk(chunk, ALERTS_DOCUMENT)) == sorted(expected)


# A unit graph of a small OpenAPI 3.0 document, in the shape of the contract tests' petstore graph. Each
# unit holds only its own leaves: the path item /alerts holds its two parameters, not its operations' leaves.
# The operations under /alerts/{id} also carry their path item's two parameters as inherited values, which
# orchestrator ruling R13d counts in an operation segment's covered set, by their source pointers.

ALERTS_URI = "file:///corpus/openapi/alerts.json"
ROOT = f"{ALERTS_URI}#"
ALERTS_PATH = f"{ALERTS_URI}#/paths/~1alerts"
LIST_ALERTS = f"{ALERTS_URI}#/paths/~1alerts/get"
RAISE_ALERT = f"{ALERTS_URI}#/paths/~1alerts/post"
ALERT_PATH = f"{ALERTS_URI}#/paths/~1alerts~1{{id}}"
SHOW_ALERT = f"{ALERTS_URI}#/paths/~1alerts~1{{id}}/get"
DELETE_ALERT = f"{ALERTS_URI}#/paths/~1alerts~1{{id}}/delete"
HEALTH_PATH = f"{ALERTS_URI}#/paths/~1health"
ERROR_SCHEMA = f"{ALERTS_URI}#/components/schemas/Error"
ALERT_SCHEMA = f"{ALERTS_URI}#/components/schemas/Alert"

ALERT_PATH_PARAMETERS = [
    {"source": ALERT_PATH, "path": "/parameters/0/name", "leaf_class": "V", "value": "id"},
    {"source": ALERT_PATH, "path": "/parameters/0/in", "leaf_class": "V", "value": "path"},
    {"source": ALERT_PATH, "path": "/parameters/1/name", "leaf_class": "V", "value": "X-Tenant"},
    {"source": ALERT_PATH, "path": "/parameters/1/in", "leaf_class": "V", "value": "header"},
]


def _edge(kind, source, target):
    return {"type": kind, "source": source, "path": None, "reference": None, "target": target, "cycle": None}


def _alerts_graph_payload():
    return {
        "document": ALERTS_URI,
        "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        "units": [
            {
                "id": ROOT,
                "type": "document",
                "display_name": "Alert service",
                "version": "3.0.3",
                "parent": None,
                "children": [ALERTS_PATH, ALERT_PATH, HEALTH_PATH, ERROR_SCHEMA, ALERT_SCHEMA],
                "filterable": {},
                "text": {"/info/title": "Alert service"},
                "other": {"/info/version": "1.0.0", "/openapi": "3.0.3"},
                "inherited": [],
                "edges": [
                    _edge("child", ROOT, ALERTS_PATH),
                    _edge("child", ROOT, ALERT_PATH),
                    _edge("child", ROOT, HEALTH_PATH),
                    _edge("child", ROOT, ERROR_SCHEMA),
                    _edge("child", ROOT, ALERT_SCHEMA),
                ],
                "size": 21,
                "position": None,
            },
            {
                "id": ALERTS_PATH,
                "type": "path_item",
                "display_name": "/alerts",
                "version": "3.0.3",
                "parent": ROOT,
                "children": [LIST_ALERTS, RAISE_ALERT],
                "filterable": {},
                "text": {},
                "other": {
                    "/parameters/0/name": "tenant",
                    "/parameters/0/in": "header",
                    "/parameters/1/name": "since",
                    "/parameters/1/in": "query",
                },
                "inherited": [],
                "edges": [
                    _edge("parent", ALERTS_PATH, ROOT),
                    _edge("child", ALERTS_PATH, LIST_ALERTS),
                    _edge("child", ALERTS_PATH, RAISE_ALERT),
                ],
                "size": 30,
                "position": None,
            },
            {
                "id": LIST_ALERTS,
                "type": "operation",
                "display_name": "GET /alerts",
                "version": "3.0.3",
                "parent": ALERTS_PATH,
                "children": [],
                "filterable": {},
                "text": {"/summary": "List alerts"},
                "other": {"/operationId": "listAlerts", "/responses/200/description": "The alerts"},
                "inherited": [],
                "edges": [_edge("parent", LIST_ALERTS, ALERTS_PATH)],
                "size": 24,
                "position": None,
            },
            {
                "id": RAISE_ALERT,
                "type": "operation",
                "display_name": "POST /alerts",
                "version": "3.0.3",
                "parent": ALERTS_PATH,
                "children": [],
                "filterable": {},
                "text": {"/summary": "Raise an alert"},
                "other": {"/operationId": "raiseAlert", "/responses/201/description": "Raised"},
                "inherited": [],
                "edges": [_edge("parent", RAISE_ALERT, ALERTS_PATH)],
                "size": 25,
                "position": None,
            },
            {
                "id": ALERT_PATH,
                "type": "path_item",
                "display_name": "/alerts/{id}",
                "version": "3.0.3",
                "parent": ROOT,
                "children": [SHOW_ALERT, DELETE_ALERT],
                "filterable": {},
                "text": {},
                "other": {
                    "/parameters/0/name": "id",
                    "/parameters/0/in": "path",
                    "/parameters/1/name": "X-Tenant",
                    "/parameters/1/in": "header",
                },
                "inherited": [],
                "edges": [
                    _edge("parent", ALERT_PATH, ROOT),
                    _edge("child", ALERT_PATH, SHOW_ALERT),
                    _edge("child", ALERT_PATH, DELETE_ALERT),
                ],
                "size": 30,
                "position": None,
            },
            {
                "id": SHOW_ALERT,
                "type": "operation",
                "display_name": "GET /alerts/{id}",
                "version": "3.0.3",
                "parent": ALERT_PATH,
                "children": [],
                "filterable": {},
                "text": {"/summary": "Show one alert"},
                "other": {"/operationId": "showAlert", "/responses/200/description": "The alert"},
                "inherited": ALERT_PATH_PARAMETERS,
                "edges": [_edge("parent", SHOW_ALERT, ALERT_PATH)],
                "size": 25,
                "position": None,
            },
            {
                "id": DELETE_ALERT,
                "type": "operation",
                "display_name": "DELETE /alerts/{id}",
                "version": "3.0.3",
                "parent": ALERT_PATH,
                "children": [],
                "filterable": {},
                "text": {"/summary": "Delete one alert"},
                "other": {"/operationId": "deleteAlert", "/responses/204/description": "Deleted"},
                "inherited": ALERT_PATH_PARAMETERS,
                "edges": [_edge("parent", DELETE_ALERT, ALERT_PATH)],
                "size": 25,
                "position": None,
            },
            {
                "id": HEALTH_PATH,
                "type": "path_item",
                "display_name": "/health",
                "version": "3.0.3",
                "parent": ROOT,
                "children": [],
                "filterable": {},
                "text": {"/summary": "Liveness"},
                "other": {},
                "inherited": [],
                "edges": [_edge("parent", HEALTH_PATH, ROOT)],
                "size": 6,
                "position": None,
            },
            {
                "id": ERROR_SCHEMA,
                "type": "schema",
                "display_name": "schema:Error",
                "version": "3.0.3",
                "parent": ROOT,
                "children": [],
                "filterable": {},
                "text": {"/description": "A failure."},
                "other": {
                    "/type": "object",
                    "/properties/code/type": "integer",
                    "/properties/message/type": "string",
                },
                "inherited": [],
                "edges": [_edge("parent", ERROR_SCHEMA, ROOT)],
                "size": 27,
                "position": None,
            },
            {
                "id": ALERT_SCHEMA,
                "type": "schema",
                "display_name": "schema:Alert",
                "version": "3.0.3",
                "parent": ROOT,
                "children": [],
                "filterable": {},
                "text": {},
                "other": {"/type": "object", "/properties/id/type": "string"},
                "inherited": [],
                "edges": [_edge("parent", ALERT_SCHEMA, ROOT)],
                "size": 14,
                "position": None,
            },
        ],
        "diagnostics": [],
    }


@pytest.fixture
def alerts_graph():
    """The unit graph of the alerts document."""
    return UnitGraph.model_validate(_alerts_graph_payload())


@pytest.mark.parametrize(
    ("units", "expected"),
    [
        pytest.param((LIST_ALERTS,), ["/paths/~1alerts/get"], id="one-operation"),
        pytest.param(
            (LIST_ALERTS, RAISE_ALERT),
            ["/paths/~1alerts/get", "/paths/~1alerts/post"],
            id="two-operations-of-one-path-item",
        ),
        pytest.param((ALERTS_PATH,), ["/paths/~1alerts/parameters"], id="path-item-alone-holds-only-its-own-leaves"),
        pytest.param((ALERTS_PATH, LIST_ALERTS, RAISE_ALERT), ["/paths/~1alerts"], id="path-item-with-its-operations"),
        pytest.param((ROOT,), ["/info", "/openapi"], id="document-root-alone-holds-only-its-own-leaves"),
        pytest.param((ERROR_SCHEMA,), ["/components/schemas/Error"], id="one-schema"),
        pytest.param(
            (SHOW_ALERT,),
            ["/paths/~1alerts~1{id}/get", "/paths/~1alerts~1{id}/parameters"],
            id="operation-with-the-path-parameters-it-inherits",
        ),
        pytest.param(
            (SHOW_ALERT, DELETE_ALERT),
            ["/paths/~1alerts~1{id}"],
            id="every-operation-of-a-path-item-with-the-parameters-they-inherit",
        ),
    ],
)
def test_segment_covers_the_minimal_pointers_of_its_member_units_own_leaves(units, expected, alerts_graph):
    segment = Segment(units=units, leaf=None)
    assert sorted(SegmentLocator(alerts_graph).locate(segment)) == sorted(expected)
