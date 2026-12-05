"""The edge documents of the baseline chunker tests.

window-512 and recursive-json cut chunks from a document's raw text and emit hits directly, each hit
covering the minimal set of RFC 6901 JSON Pointers its chunk covers. The two checks both chunkers' tests
make, which covered pointers name nothing in the original document and which operations no hit covers,
are tests/conftest.py's unresolved_pointers and uncovered_operations fixtures, written from RFC 6901 rather
than taken from the product or evaluation package, so a slip in either package cannot hide itself.

The two edge documents are small hand-written API descriptions. Their keys are sorted at every level, so the
minified text lists the leaves in one order whether or not the minifier sorts keys. They carry the edge
inputs that the hand documents of tests/partitions/hand_documents.py do not: keys with ~, / and
braces, and non-ASCII and control characters. The empty containers, null, false, the empty key and the
Swagger 2.0 root are those hand documents'.
"""

from types import SimpleNamespace

TILDE_SLASH_AND_BRACES = SimpleNamespace(
    name="alerts.json",
    document={
        "components": {
            "schemas": {
                "Alert": {
                    "properties": {
                        "id": {"type": "string"},
                        "level": {"enum": ["info", "warn"], "type": "string"},
                    },
                    "type": "object",
                },
            },
        },
        "info": {"title": "Alert service", "version": "1.0.0", "x-a~b/c": "tilde and slash"},
        "openapi": "3.0.3",
        "paths": {
            "/alerts": {
                "get": {
                    "operationId": "listAlerts",
                    "responses": {"200": {"description": "The alerts"}},
                    "summary": "List alerts",
                },
                "parameters": [{"in": "header", "name": "X-Tenant"}, {"in": "query", "name": "since"}],
                "post": {
                    "operationId": "raiseAlert",
                    "requestBody": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Alert"}}},
                    },
                    "summary": "Raise an alert",
                },
            },
            "/alerts/{id}": {
                "delete": {"operationId": "deleteAlert", "responses": {"204": {"description": "Deleted"}}},
                "get": {"operationId": "showAlert", "security": [], "summary": "Show one alert"},
            },
            "/~user/files/{path}": {"put": {"operationId": "storeFile", "summary": "Store one file"}},
        },
    },
)

UNICODE_AND_CONTROL_CHARACTERS = SimpleNamespace(
    name="cafes.json",
    document={
        "info": {
            "description": "Ein Café in 東京 – カフェ ☕; team \U0001f469‍\U0001f4bb; é beside é",
            "title": 'Line one\nLine "two"\twith \\ backslash',
        },
        "openapi": "3.1.0",
        "paths": {
            "/cafés/{名前}": {
                "get": {"operationId": "showCafé", "summary": "Zeige ein Café – ü ö ß"},
                "patch": {
                    "operationId": "renameCafé",
                    "summary": "<b>rename</b> %s {0}; DROP TABLE cafes;--",
                },
            },
            "/תפריט": {
                "get": {"operationId": "showMenu", "summary": "תפריט היום"},
            },
        },
    },
)
