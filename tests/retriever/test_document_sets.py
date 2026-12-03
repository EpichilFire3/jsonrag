"""A retriever built from a set of documents: one index and one ranking, every result, hit and diagnostic carrying its
document's name as `<document>#<pointer>`, the set's card, and the documents a recognising class skips (generalization
spec, Behaviour 13 and 14).

A document's name is its path as the caller gave it, with its position for a document of a stream; text is named by its
position in the list. Every file is given as `specs/<name>`, relative to the test's directory.
"""

import json
import re

import pytest
import tiktoken
from document_set_fixtures import (
    build_recognising_class,
    describe,
    describe_kind,
    enter_specs,
    write_document,
    write_stream,
)

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.validation import CoercionDiagnostic, SkippedDocument

O200K_BASE = tiktoken.get_encoding("o200k_base")
LONG_TITLE = " ".join(["hello"] * 1000)
COERCIBLE_LIMIT = {"name": "limit", "in": "query", "required": "false", "schema": {"type": "integer"}}


@pytest.fixture
def specs(tmp_path, monkeypatch):
    enter_specs(tmp_path, monkeypatch)


@pytest.fixture(scope="module")
def pets_retriever(tmp_path_factory):
    """The class whose mapping recognises a document by `x-kind` being `Pets`."""
    return build_recognising_class(tmp_path_factory.mktemp("recognising-mapping"))


def write_three():
    """Pets and stores share the word "adoption"; all three share "desk" or "fair"."""
    return [
        write_document("pets.json", describe("Pets", "/pets", "adoption desk")),
        write_document("orders.json", describe("Orders", "/orders", "shipping desk")),
        write_document("stores.json", describe("Stores", "/stores", "adoption fair")),
    ]


def describe_two_operations(title, path):
    """A valid document with a GET and a POST at path."""
    document = describe(title, path, f"{title} desk")
    document["paths"][path]["post"] = {"summary": f"add to {title}", "responses": {"200": {"description": "ok"}}}
    return document


def test_hits_of_a_set_carry_their_document_name(specs):
    retriever = OpenAPI30Retriever(write_three())
    hits = retriever.search("adoption")
    assert {hit.pointer for hit in hits} == {
        "specs/pets.json#/paths/~1pets/get",
        "specs/stores.json#/paths/~1stores/get",
    }


def test_one_ranking_returns_results_from_every_document(specs):
    retriever = OpenAPI30Retriever(write_three())
    context = retriever.retrieve("adoption desk")
    # Three primary units in all, so the top 10 holds every one; a pointer without its document would not split.
    assert {pointer.split("#")[0] for match in context.results for pointer in match.pointers} == {
        "specs/pets.json",
        "specs/orders.json",
        "specs/stores.json",
    }


def test_get_in_a_set_returns_the_node_of_the_named_document(specs):
    retriever = OpenAPI30Retriever(write_three())
    result = retriever.get("specs/orders.json#/paths/~1orders/get")
    assert result.pointer == "specs/orders.json#/paths/~1orders/get"


def test_get_in_a_set_looks_only_in_the_named_document(specs):
    retriever = OpenAPI30Retriever(write_three())
    # /paths/~1orders/get is a node of orders.json, not of pets.json.
    with pytest.raises(ValueError, match="pointer"):
        retriever.get("specs/pets.json#/paths/~1orders/get")


def test_expand_in_a_set_takes_the_document_and_the_pointer(specs):
    retriever = OpenAPI30Retriever(write_three())
    result = retriever.expand("specs/stores.json#/paths/~1stores/get")
    assert result.pointer == "specs/stores.json#/paths/~1stores/get"


def test_find_pointers_answers_each_document_in_turn(specs):
    retriever = OpenAPI30Retriever(write_three())
    assert retriever.find_pointers("$.paths.*.get") == [
        "specs/pets.json#/paths/~1pets/get",
        "specs/orders.json#/paths/~1orders/get",
        "specs/stores.json#/paths/~1stores/get",
    ]


def test_search_within_a_document_name_keeps_to_that_document(specs):
    retriever = OpenAPI30Retriever(write_three())
    hits = retriever.search("desk", within="specs/orders.json#")
    assert {hit.pointer for hit in hits} == {"specs/orders.json#/paths/~1orders/get"}


def test_coercion_diagnostic_of_a_set_names_its_document(specs):
    coercing = describe("Orders", "/orders", "shipping desk")
    coercing["paths"]["/orders"]["get"]["parameters"] = [COERCIBLE_LIMIT]
    documents = [
        write_document("pets.json", describe("Pets", "/pets", "adoption desk")),
        write_document("orders.json", coercing),
    ]
    retriever = OpenAPI30Retriever(documents)
    coercions = [entry for entry in retriever.diagnostics if isinstance(entry, CoercionDiagnostic)]
    assert {entry.document for entry in coercions} == {"specs/orders.json"}


@pytest.mark.parametrize(
    ("name", "pointer"),
    [
        pytest.param("pets.json", "specs/pets.json#/paths/~1pets/get", id="relative"),
        pytest.param("pet shop é.json", "specs/pet shop é.json#/paths/~1pets/get", id="spaces-and-unicode"),
    ],
)
def test_path_is_named_as_the_caller_gave_it(specs, name, pointer):
    documents = [
        write_document(name, describe("Pets", "/pets", "adoption desk")),
        write_document("orders.json", describe("Orders", "/orders", "shipping desk")),
    ]
    hits = OpenAPI30Retriever(documents).search("adoption")
    assert [hit.pointer for hit in hits] == [pointer]


def test_document_of_a_stream_is_named_by_its_path_and_position(specs):
    stream = write_stream(
        "pair.yaml",
        describe("Pets", "/pets", "adoption desk"),
        describe("Orders", "/orders", "shipping desk"),
    )
    hits = OpenAPI30Retriever(stream).search("desk")
    # The spec says a stream's document is named by its position, not whether counting starts at 0 or at 1: accept both.
    assert {hit.pointer for hit in hits} in (
        {"specs/pair.yaml[0]#/paths/~1pets/get", "specs/pair.yaml[1]#/paths/~1orders/get"},
        {"specs/pair.yaml[1]#/paths/~1pets/get", "specs/pair.yaml[2]#/paths/~1orders/get"},
    )


def test_texts_of_a_list_get_one_name_each():
    texts = [
        json.dumps(describe("Pets", "/pets", "adoption desk")),
        json.dumps(describe("Orders", "/orders", "shipping desk")),
    ]
    hits = OpenAPI30Retriever(texts).search("desk")
    names = {hit.pointer.split("#")[0] for hit in hits}
    pointers = {hit.pointer.split("#")[1] for hit in hits}
    assert (len(names), pointers) == (2, {"/paths/~1pets/get", "/paths/~1orders/get"})


def test_identical_texts_are_two_documents_of_a_set():
    text = json.dumps(describe("Pets", "/pets", "adoption desk"))
    hits = OpenAPI30Retriever([text, text]).search("adoption")
    assert len({hit.pointer for hit in hits}) == 2


def test_list_of_one_is_a_set_whose_pointers_name_the_document(specs):
    retriever = OpenAPI30Retriever([write_document("pets.json", describe("Pets", "/pets", "adoption desk"))])
    assert retriever.get("specs/pets.json#/paths/~1pets/get").pointer == "specs/pets.json#/paths/~1pets/get"


def test_class_without_recognition_skips_nothing(specs):
    assert OpenAPI30Retriever(write_three()).skipped == ()


def write_mixed_kinds():
    """Two documents of the recognised kind around one of another kind and one that says no kind."""
    return [
        write_document("pets.json", describe_kind("Pets", "Pets", "/pets", "adoption desk")),
        write_document("orders.json", {"x-kind": "Orders", "count": 3}),
        write_document("notes.json", {"title": "Shop notes"}),
        write_document("stores.json", describe_kind("Pets", "Stores", "/stores", "adoption fair")),
    ]


def test_recognising_class_lists_other_documents_as_skipped(specs, pets_retriever):
    retriever = pets_retriever(write_mixed_kinds())
    assert set(retriever.skipped) == {
        SkippedDocument(name="specs/orders.json", found="Orders"),
        SkippedDocument(name="specs/notes.json", found=None),
    }


def test_recognising_class_holds_every_recognised_document(specs, pets_retriever):
    retriever = pets_retriever(write_mixed_kinds())
    hits = retriever.search("adoption")
    assert {hit.pointer for hit in hits} == {
        "specs/pets.json#/paths/~1pets/get",
        "specs/stores.json#/paths/~1stores/get",
    }


def test_stream_lists_its_documents_of_another_kind_as_skipped(specs, pets_retriever):
    stream = write_stream(
        "install.yaml",
        describe_kind("Pets", "Pets", "/pets", "adoption desk"),
        {"x-kind": "Orders", "count": 3},
        describe_kind("Pets", "Stores", "/stores", "adoption fair"),
    )
    retriever = pets_retriever(stream)
    # The spec says a stream's document is named by its position, not whether counting starts at 0 or at 1: accept both.
    assert set(retriever.skipped) in (
        {SkippedDocument(name="specs/install.yaml[1]", found="Orders")},
        {SkippedDocument(name="specs/install.yaml[2]", found="Orders")},
    )


FOUR = (
    ("pets.json", "Pets", "/pets"),
    ("orders.json", "Orders", "/orders"),
    ("stores.json", "Stores", "/stores"),
    ("carts.json", "Carts", "/carts"),
)


def write_four():
    """Four documents of two operations each, so 4 is the number of documents alone (8 operations in all)."""
    return [write_document(name, describe_two_operations(title, path)) for name, title, path in FOUR]


def test_set_card_gives_the_number_of_documents(specs):
    card = OpenAPI30Retriever(write_four()).card
    assert "4" in re.findall(r"\d+(?:\.\d+)*", card)


def test_set_card_has_a_line_for_each_document(specs):
    card = OpenAPI30Retriever(write_four()).card
    lines = card.splitlines()
    # The spec does not say what a document's line holds, so a line holding the document's name or its title counts.
    names_and_titles = [(f"specs/{name}", title) for name, title, _path in FOUR]
    without_a_line = [
        name for name, title in names_and_titles if not any(name in line or title in line for line in lines)
    ]
    assert without_a_line == []


def test_set_card_is_trimmed_to_at_most_800_tokens(specs):
    documents = [
        write_document("pets.json", describe(LONG_TITLE, "/pets", "adoption desk")),
        write_document("orders.json", describe(LONG_TITLE, "/orders", "shipping desk")),
    ]
    card = OpenAPI30Retriever(documents).card
    # A card cut far below the cap, or to nothing, would also be under it.
    assert 0 < len(O200K_BASE.encode_ordinary(card)) <= 800
