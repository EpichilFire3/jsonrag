"""Every render header and stub carries the unit's id as the tools accept it (spec Behaviour 1): its JSON Pointer in a
single document, `<document>#<pointer>` in a document set; and a tool given that id returns the unit.

Where on the header line the id sits is not fixed, so a header is read as its first line holding the id. The rest unit
is left off here: the spec gives no id for a unit of no single pointer. The documents are small, so they are built
with the whole document off where a criterion needs ranked results (spec Behaviour 3).
"""

import json

import pytest
from document_set_fixtures import enter_specs, write_document
from matching_fixtures import hello

from jsonrag.known_retrievers import CycloneDX15Retriever
from jsonrag.openapi_retrievers import OpenAPI30Retriever

SBOM = {
    "bomFormat": "CycloneDX",
    "specVersion": "1.5",
    "version": 1,
    "components": [
        {"type": "library", "bom-ref": "pkg:alpha", "name": "alphalib", "version": "1.0.0"},
        {"type": "library", "bom-ref": "pkg:beta", "name": "betalib", "version": "2.0.0"},
        {"type": "library", "bom-ref": "pkg:gamma", "name": "zephyrine", "version": "3.0.0"},
    ],
}
THIRD = "/components/2"


def test_header_of_the_third_cyclonedx_component_shows_its_pointer():
    retriever = CycloneDX15Retriever(json.dumps(SBOM), whole_document=False, rest_unit=False)
    results = retriever.retrieve("zephyrine").results
    headers = [result.text.partition("\n")[0] for result in results if result.pointers[0] == THIRD]
    assert [THIRD in header for header in headers] == [True]


def test_get_tool_given_the_pointer_of_the_third_component_returns_it():
    retriever = CycloneDX15Retriever(json.dumps(SBOM))
    text, is_error = retriever.call_tool("get", {"pointer": THIRD}, schema=True)
    assert ("zephyrine" in text, "alphalib" in text, "betalib" in text, is_error) == (True, False, False, False)


def describe(title, path, summary, words=0):
    """A valid OpenAPI 3.0 document with one GET operation at path, its description n words of "hello"."""
    operation = {"summary": summary, "responses": {"200": {"description": "ok"}}}
    if words:
        operation["description"] = hello(words)
    return {"openapi": "3.0.3", "info": {"title": title, "version": "1.0.0"}, "paths": {path: {"get": operation}}}


LEDGER_ID = "specs/long.json#/paths/~1ledger/get"
TILL_ID = "specs/short.json#/paths/~1till/get"


@pytest.fixture
def ledger_set(tmp_path, monkeypatch):
    """A set of two documents: one operation of 1,000 tokens and a little, one of a few dozen."""
    enter_specs(tmp_path, monkeypatch)
    return [
        write_document("long.json", describe("Long", "/ledger", "Read the ledger", words=1000)),
        write_document("short.json", describe("Short", "/till", "Open the till")),
    ]


def test_every_header_and_stub_of_a_set_shows_document_and_pointer(ledger_set):
    retriever = OpenAPI30Retriever(ledger_set, rest_unit=False)
    # 600 tokens hold the card, the long operation's stub and the short one's render, never the long render.
    results = retriever.retrieve("ledger till", budget=600).results
    shown = sorted(
        (result.pointers[0], result.is_stub, result.pointers[0] in result.text.partition("\n")[0]) for result in results
    )
    assert shown == [(LEDGER_ID, True, True), (TILL_ID, False, True)]


@pytest.mark.parametrize(
    ("unit_id", "summary"),
    [
        pytest.param(LEDGER_ID, "Read the ledger", id="long-document"),
        pytest.param(TILL_ID, "Open the till", id="short-document"),
    ],
)
def test_get_tool_given_a_set_id_returns_its_unit(ledger_set, unit_id, summary):
    retriever = OpenAPI30Retriever(ledger_set, rest_unit=False)
    text, is_error = retriever.call_tool("get", {"pointer": unit_id}, schema=True)
    assert (summary in text, is_error) == (True, False)
