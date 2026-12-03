"""What is too deep to walk is refused by name, never with a RecursionError (core-promotion spec, requirements 84 and 86).

A recursive walk takes at least one of Python's 1,000 stack frames a level. A chain of 1,000 schemas, each the items of the
one before, is therefore too deep for every such walk, while its text is a few tokens a level. In CHAIN no operation
refers to the chain, so the build, which renders the operations, does not walk it.

A RecursionError of the caller's own embedder says nothing about the document and reaches the caller (requirement 35).
"""

import json

import pytest

from jsonrag import OpenAPI30Retriever, OpenAPI31Retriever
from jsonrag.loader import DEFAULT_CAPS
from jsonrag.protocols import Embedder
from jsonrag.search_arguments import SearchRefused
from jsonrag.validation import DocumentRefused

TOO_LONG = 1000
FIRST = "/components/schemas/Link0"
LAST = "/components/schemas/Link999"


def link(number):
    return {"$ref": f"#/components/schemas/Link{number}"}


def describe(version, schemas, answer=None):
    response = {"description": "Done"}
    if answer is not None:
        response["content"] = {"application/json": {"schema": answer}}
    return {
        "openapi": version,
        "info": {"title": "Chains", "version": "1.0.0"},
        "paths": {"/chains": {"get": {"responses": {"200": response}}}},
        "components": {"schemas": schemas},
    }


def write_chain(links):
    """Schemas that are each the items of the one before; the last is a date."""
    chain = {f"Link{number}": {"items": link(number + 1)} for number in range(links - 1)}
    return {**chain, f"Link{links - 1}": {"type": "string", "format": "date"}}


def write_nested():
    """One schema nested to just under the loader's depth cap, counting the root, components and schemas."""
    schema = {}
    for _level in range(DEFAULT_CAPS.depth - 5):
        schema = {"items": schema}
    return {"Nested": schema}


@pytest.fixture(scope="module")
def chain():
    return OpenAPI30Retriever(json.dumps(describe("3.0.3", write_chain(TOO_LONG))))


def test_chain_of_100_component_schemas_builds():
    schemas = {f"Link{number}": {"type": "object", "properties": {"next": link(number + 1)}} for number in range(99)}
    schemas["Link99"] = {"type": "string", "description": "The last link"}
    retriever = OpenAPI30Retriever(json.dumps(describe("3.0.3", schemas, answer=link(0))))
    assert "The last link" in retriever.get("/paths/~1chains/get").text


@pytest.mark.parametrize(
    ("retriever_class", "document"),
    [
        pytest.param(
            OpenAPI30Retriever, describe("3.0.3", write_chain(TOO_LONG), answer=link(0)), id="chain-of-references"
        ),
        pytest.param(OpenAPI31Retriever, describe("3.1.0", write_nested()), id="nested-component-schema"),
    ],
)
def test_document_too_deep_to_walk_is_refused_by_name(tmp_path, retriever_class, document):
    path = tmp_path / "bottomless.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(DocumentRefused, match=r"bottomless\.json") as refusal:
        retriever_class(path)
    assert "deep" in str(refusal.value).lower()


class EndlessEmbedder(Embedder):
    """An embedder whose own code recurses without end."""

    @property
    def model(self):
        return "test/endless-embedder"

    @property
    def revision(self):
        return "2222222222222222222222222222222222222222"

    @property
    def input_limit(self):
        return 512

    def count_tokens(self, texts, mode):
        return [len(text.split()) + 2 for text in texts]

    def embed(self, texts, mode):
        raise RecursionError("the embedder called itself")


def test_recursion_error_of_the_embedder_reaches_the_caller():
    text = json.dumps(describe("3.0.3", {"Pet": {"type": "object"}}))
    with pytest.raises(RecursionError, match=r"^the embedder called itself$"):
        OpenAPI30Retriever(text, embedder=EndlessEmbedder())


@pytest.mark.parametrize("method", ["get", "expand"])
def test_pointer_too_deep_to_walk_is_refused_by_name(chain, method):
    with pytest.raises(ValueError, match=FIRST):
        getattr(chain, method)(FIRST)


def test_path_that_descends_too_deep_is_refused_in_the_same_words_by_the_tool(chain):
    arguments = {"jsonpath": "$..[?@.format == 'date']"}
    with pytest.raises(SearchRefused, match="jsonpath") as refusal:
        chain.search(**arguments)
    assert tuple(chain.call_tool("search", arguments)) == (str(refusal.value), True)


def test_name_path_is_answered_at_any_depth(chain):
    hits = chain.search(jsonpath="$..format")
    assert [(hit.pointer, hit.matches) for hit in hits] == [(LAST, (f"{LAST}/format",))]
