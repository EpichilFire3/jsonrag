"""A canary on the installed jsonschema: the names of the keys a metaschema does not allow are read from its
additionalProperties message, so a release that words or quotes it otherwise fails here (core-promotion spec, Addendum 11,
Verification).

The message puts each name in quotes and commas between them, so the names here hold both. Plain names, and the message's
other form, are in test_document_coercion.py.
"""

import json

import pytest

from jsonrag import OpenAPI30Retriever


@pytest.mark.parametrize(
    "names",
    [
        pytest.param(["owner's"], id="apostrophe"),
        pytest.param(['say "hi"'], id="double-quotes"),
        pytest.param(["cache", "cache, owner"], id="comma-beside-a-plain-name"),
        pytest.param(["cache', 'owner"], id="quote-comma-quote"),
    ],
)
def test_stray_key_is_read_whatever_punctuation_it_holds(change_document, list_coercions, names):
    written = change_document("3.0", {("paths", "/pets", "get", name): 60 for name in names})
    retriever = OpenAPI30Retriever(json.dumps(written))
    assert (list_coercions(retriever), retriever.document) == (
        [(f"/paths/~1pets/get/{name}", 60, "omitted") for name in names],
        change_document("3.0", {}),
    )
