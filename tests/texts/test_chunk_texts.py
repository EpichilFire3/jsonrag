"""A window-512 or recursive-json chunk's text: the chunk's own text, under the breadcrumb
(.spec/p1-retrieval-build.md, Behaviour 5; ticket criterion 8; orchestrator ruling R1).

- none: the chunk's own text, as it is.
- long: one line above it, the document title, the owning operation's "<METHOD> <path>" when the longest
  common JSON Pointer prefix of the chunk's covered pointers lies inside one operation's subtree, and that
  prefix, joined by " > ". The prefix is taken over whole reference tokens: /paths/~1alerts/post/summary
  and /paths/~1alerts~1{id}/get/operationId share /paths, not /paths/~1alerts; responses/200 and
  responses/206 share responses, not responses/20. An empty part is left out, the root pointer included.
  A chunk keeps ruling R1 even under a path item with a summary: /alerts has one, and it is not part of a
  chunk's breadcrumb (orchestrator ruling R24b).
- short: the owning operation's "<METHOD> <path>" when there is one, else nothing.

The hits are hand-built against the documents of conftest.py and named as their graphs name them; two more
sets are cut from alerts.json by the real baseline chunkers. A hand-built hit's text is a stand-in: the
composition reads the covered pointers and writes the text as it is.
"""

import pytest

from jsonrag.contracts import Hit
from p1_retrieval.chunkers import cut_windows, split_recursive_json
from p1_retrieval.texts import compose_chunk_text

NONE = "none"
SHORT = "short"
LONG = "long"

CHUNK = "a chunk of the minified document"


def alerts_chunk(*pointers):
    """A hit from alerts.json covering exactly the pointers given."""
    return Hit(document="alerts.json", pointers=pointers, text=CHUNK)


def untitled_chunk(*pointers):
    """A hit from untitled.json covering exactly the pointers given."""
    return Hit(document="untitled.json", pointers=pointers, text=CHUNK)


@pytest.mark.parametrize(
    "hit",
    [
        pytest.param(alerts_chunk("/paths/~1alerts/get/summary"), id="inside-one-operation"),
        pytest.param(
            alerts_chunk("/paths/~1alerts/get/summary", "/paths/~1alerts/post/operationId"),
            id="straddling-two-operations",
        ),
        pytest.param(alerts_chunk("/info", "/openapi"), id="outside-every-operation"),
    ],
)
def test_chunk_text_without_breadcrumb_is_its_own_text(hit, alerts_graph):
    assert compose_chunk_text(hit, alerts_graph, NONE) == "a chunk of the minified document"


@pytest.mark.parametrize(
    ("graph", "hit", "text"),
    [
        pytest.param(
            "alerts_graph",
            alerts_chunk("/paths/~1alerts/get/summary"),
            "Alert service > GET /alerts > /paths/~1alerts/get/summary\na chunk of the minified document",
            id="one-leaf-inside-an-operation-without-its-path-item-summary",
        ),
        pytest.param(
            "alerts_graph",
            alerts_chunk("/paths/~1alerts/get"),
            "Alert service > GET /alerts > /paths/~1alerts/get\na chunk of the minified document",
            id="whole-operation",
        ),
        pytest.param(
            "alerts_graph",
            alerts_chunk("/paths/~1alerts/get/responses/200/description", "/paths/~1alerts/get/summary"),
            "Alert service > GET /alerts > /paths/~1alerts/get\na chunk of the minified document",
            id="two-leaves-of-one-operation",
        ),
        pytest.param(
            "alerts_graph",
            alerts_chunk("/paths/~1alerts/get/responses/200", "/paths/~1alerts/get/responses/206"),
            "Alert service > GET /alerts > /paths/~1alerts/get/responses\na chunk of the minified document",
            id="keys-sharing-leading-characters",
        ),
        pytest.param(
            "alerts_graph",
            alerts_chunk("/paths/~1alerts/get/summary", "/paths/~1alerts/post/operationId"),
            "Alert service > /paths/~1alerts\na chunk of the minified document",
            id="two-operations-of-one-path-item",
        ),
        pytest.param(
            "alerts_graph",
            alerts_chunk("/paths/~1alerts/post/summary", "/paths/~1alerts~1{id}/get/operationId"),
            "Alert service > /paths\na chunk of the minified document",
            id="path-key-extending-another",
        ),
        pytest.param(
            "alerts_graph",
            alerts_chunk(
                "/paths/~1alerts/get/operationId",
                "/paths/~1alerts/get/summary",
                "/paths/~1alerts/post/summary",
            ),
            "Alert service > /paths/~1alerts\na chunk of the minified document",
            id="three-pointers-the-last-diverging-earliest",
        ),
        pytest.param(
            "alerts_graph",
            alerts_chunk(
                "/paths/~1alerts/post/summary",
                "/paths/~1alerts/get/summary",
                "/paths/~1alerts/get/operationId",
            ),
            "Alert service > /paths/~1alerts\na chunk of the minified document",
            id="three-pointers-in-reverse-order",
        ),
        pytest.param(
            "alerts_graph",
            alerts_chunk("/paths/~1alerts/get", "/paths/~1alerts/parameters"),
            "Alert service > /paths/~1alerts\na chunk of the minified document",
            id="operation-beside-its-path-level-parameters",
        ),
        pytest.param(
            "alerts_graph",
            alerts_chunk(
                "/paths/~1~0user~1files~1{path}/put/operationId",
                "/paths/~1~0user~1files~1{path}/put/summary",
            ),
            "Alert service > PUT /~user/files/{path} > /paths/~1~0user~1files~1{path}/put\n"
            "a chunk of the minified document",
            id="tilde-and-slash-escaped-in-the-prefix",
        ),
        pytest.param(
            "alerts_graph",
            alerts_chunk("/components/schemas/Alert"),
            "Alert service > /components/schemas/Alert\na chunk of the minified document",
            id="component-without-an-operation",
        ),
        pytest.param(
            "alerts_graph",
            alerts_chunk("/info", "/openapi"),
            "Alert service\na chunk of the minified document",
            id="root-common-prefix-left-out",
        ),
        pytest.param(
            "untitled_graph",
            untitled_chunk("/paths/~1alerts/get/summary"),
            "untitled.json > GET /alerts > /paths/~1alerts/get/summary\na chunk of the minified document",
            id="document-without-a-title-named-by-its-uri",
        ),
    ],
)
def test_long_breadcrumb_of_a_chunk_names_title_owning_operation_and_common_prefix(graph, hit, text, request):
    assert compose_chunk_text(hit, request.getfixturevalue(graph), LONG) == text


@pytest.mark.parametrize(
    ("hit", "text"),
    [
        pytest.param(
            alerts_chunk("/paths/~1alerts/get/summary"),
            "GET /alerts\na chunk of the minified document",
            id="inside-one-operation",
        ),
        pytest.param(
            alerts_chunk("/paths/~1~0user~1files~1{path}/put"),
            "PUT /~user/files/{path}\na chunk of the minified document",
            id="whole-operation-under-a-path-with-tilde-and-slashes",
        ),
        pytest.param(
            alerts_chunk("/paths/~1alerts/get/summary", "/paths/~1alerts/post/operationId"),
            "a chunk of the minified document",
            id="straddling-two-operations-gets-nothing",
        ),
        pytest.param(
            alerts_chunk("/components/schemas/Alert"),
            "a chunk of the minified document",
            id="component-gets-nothing",
        ),
    ],
)
def test_short_breadcrumb_of_a_chunk_is_its_owning_operation(hit, text, alerts_graph):
    assert compose_chunk_text(hit, alerts_graph, SHORT) == text


@pytest.mark.parametrize(
    ("chunker", "size"),
    [
        pytest.param(cut_windows, 32, id="window"),
        pytest.param(split_recursive_json, 64, id="recursive-json"),
    ],
)
def test_baseline_chunk_text_without_breadcrumb_is_the_chunk_text(chunker, size, alerts_document, alerts_graph):
    hits = chunker("alerts.json", alerts_document, size)
    assert [compose_chunk_text(hit, alerts_graph, NONE) for hit in hits] == [hit.text for hit in hits]
