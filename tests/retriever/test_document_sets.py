"""A retriever built from a set of documents: one index and one ranking, every result, hit and diagnostic carrying its
document's name as `<document>#<pointer>`, the set's card, and the documents a recognising class skips.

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
from matching_fixtures import QUERY, OrderEmbedder, fill, hello, read

from jsonrag.openapi_retrievers import OpenAPI30Retriever, OpenAPI31Retriever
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
    retriever = OpenAPI30Retriever(write_three(), whole_document=False, rest_unit=False, result_cap=10)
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
    # A stream's document is named by its position; whether counting starts at 0 or at 1 is left free, so accept both.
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
    # A stream's document is named by its position; whether counting starts at 0 or at 1 is left free, so accept both.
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
    # What a document's line holds is left free, so a line holding the document's name or its title counts.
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


def describe_second_row():
    """60 operations. The first-ranked, /second, references a component of 1,000 tokens; the other 59 are small."""
    document = {
        "openapi": "3.0.3",
        "info": {"title": "Second", "version": "1.0.0"},
        "paths": {"/second": read("readSecond", "Read the second row", schema="Second")},
        "components": {"schemas": {"Second": {"type": "string", "description": hello(1000)}}},
    }
    return fill(document, 60)


def describe_stalls():
    """60 small operations, none of them at a path of describe_second_row."""
    paths = {f"/stall{number:03d}": read(f"readStall{number:03d}", f"Read stall {number:03d}") for number in range(60)}
    return {"openapi": "3.0.3", "info": {"title": "Stalls", "version": "1.0.0"}, "paths": paths}


def test_size_rule_counts_primary_units_over_the_set(specs):
    first = write_document("second.json", describe_second_row())
    stalls = write_document("stalls.json", describe_stalls())
    embedder = OrderEmbedder(["/second"])
    # A numeric cap leaves the division to the size rule (spec Behaviour 2); the whole document and the rest unit are off.
    ranked = {"whole_document": False, "rest_unit": False, "result_cap": 10}
    alone = OpenAPI30Retriever(first, embedder=embedder, ranking="dense", **ranked).retrieve(QUERY).results[0]
    together = (
        OpenAPI30Retriever([first, stalls], embedder=embedder, ranking="dense", **ranked).retrieve(QUERY).results[0]
    )
    # The size rule counts 120 primary units over the set, not the 60 of either document. Under the rule for few units
    # the top result keeps its whole render (1,000 tokens of reference); under the rule for many units it gets an equal
    # share of the 8,000-token list (800 tokens), so the 1,000-token reference is not shown whole. How a reference cut
    # by the share is marked is left free, so only the reference's text is observed.
    assert (alone.pointers[0], hello(1000) in alone.text) == ("/paths/~1second/get", True)
    assert (together.pointers[0], hello(1000) in together.text) == ("specs/second.json#/paths/~1second/get", False)


def describe_crate_chain():
    """Crate references Box, Box Tag and Tag Maker; the last three hold 3,000 tokens each, so an expansion of Crate
    stops at 4,000 tokens with the reference to Tag left as an `$omitted` marker."""

    def linked(target, **keys):
        return {"type": "object", **keys, "properties": {target.lower(): {"$ref": f"#/components/schemas/{target}"}}}

    schemas = {
        "Crate": linked("Box"),
        "Box": linked("Tag", description=hello(3000)),
        "Tag": linked("Maker", description=hello(3000)),
        "Maker": {"type": "string", "description": hello(3000)},
    }
    return {**describe("Chain", "/chain", "chain desk"), "components": {"schemas": schemas}}


def describe_folders():
    """An operation whose response references a record of 5,000 tokens, which a default render leaves as a marker."""
    return {
        "openapi": "3.0.3",
        "info": {"title": "Folders", "version": "1.0.0"},
        "paths": {"/folders": read("readFolder", "Read one folder", schema="Record")},
        "components": {"schemas": {"Record": {"type": "string", "description": hello(5000)}}},
    }


def give_back(retriever, marker):
    """What a caller does with a reference shown in a result: ask for its node by `get` and by the `expand_ref` tool."""
    answer = retriever.call_tool("expand_ref", {"pointer": marker}, measured=True, schema=False)
    return (retriever.get(marker).pointer, answer.is_error)


def test_reference_left_closed_by_get_names_its_document_and_is_taken_back(specs):
    documents = [write_document("folders.json", describe_folders()), write_document("stalls.json", describe_stalls())]
    retriever = OpenAPI30Retriever(documents)
    result = retriever.get("specs/folders.json#/paths/~1folders/get")
    marker = "specs/folders.json#/components/schemas/Record"
    # A reference of a set's result is `<document>#<pointer>`, as a call that takes a pointer takes it.
    assert (result.closed_references, marker in result.text, give_back(retriever, marker)) == (
        (marker,),
        True,
        (marker, False),
    )


def test_reference_omitted_by_expand_names_its_document_and_is_taken_back(specs):
    documents = [write_document("chain.json", describe_crate_chain()), write_document("stalls.json", describe_stalls())]
    retriever = OpenAPI30Retriever(documents)
    result = retriever.expand("specs/chain.json#/components/schemas/Crate")
    marker = "specs/chain.json#/components/schemas/Tag"
    omitted = result.value["properties"]["box"]["properties"]["tag"]["$omitted"]
    assert (omitted, result.closed_references, marker in result.text, give_back(retriever, marker)) == (
        marker,
        (marker,),
        True,
        (marker, False),
    )


def test_reference_of_a_search_hit_names_its_document_and_is_taken_back(specs):
    closed = {"$ref": "#/components/schemas/Address", "description": "Where the bill goes"}
    schemas = {
        "Person": {"properties": {"home": closed, "surname": {"type": "string"}}},
        "Address": {"properties": {"street": {"type": "string"}}},
    }
    document = {**describe("People", "/people", "people desk"), "openapi": "3.1.0", "components": {"schemas": schemas}}
    stalls = {**describe("Stalls", "/stalls", "stall desk"), "openapi": "3.1.0"}
    retriever = OpenAPI31Retriever([write_document("people.json", document), write_document("stalls.json", stalls)])
    (hit,) = retriever.search("bill")
    marker = "specs/people.json#/components/schemas/Address"
    assert (hit.pointer, hit.value["properties"]["home"]["$ref"], marker in hit.text, give_back(retriever, marker)) == (
        "specs/people.json#/components/schemas/Person",
        marker,
        True,
        (marker, False),
    )


def test_get_method_refuses_a_bare_pointer_and_get_and_expand_ref_tools_resolve_a_single_documents_and_miss_a_shared(
    specs,
):
    documents = [write_document("chain.json", describe_crate_chain()), write_document("stalls.json", describe_stalls())]
    retriever = OpenAPI30Retriever(documents)
    bare = "#/components/schemas/Tag"
    # The method still refuses a pointer with no document name; a tool resolves it loosely (spec item 10).
    with pytest.raises(ValueError, match=re.escape("<document>#<pointer>")):
        retriever.get(bare)
    # Only chain.json has a node at /components/schemas/Tag; both documents have one at /info/title.
    shared = "#/info/title"
    tools = [("get", {"measured": False, "schema": True}), ("expand_ref", {"measured": True, "schema": False})]
    is_error = {
        (name, pointer): retriever.call_tool(name, {"pointer": pointer}, **flags).is_error
        for name, flags in tools
        for pointer in (bare, shared)
    }
    assert is_error == {
        ("get", bare): False,
        ("get", shared): True,
        ("expand_ref", bare): False,
        ("expand_ref", shared): True,
    }
