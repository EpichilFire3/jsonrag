"""What a set of documents refuses, and with which error.

A broken recognised document, a file that does not parse and a document over a limit refuse the whole set, naming it;
a set with nothing recognised, a name given twice and an empty list raise too. On a set, a pointer names its document.
The set's one refusal carries each broken document's failures with their proposed fixes, and an approved fix applies
to the document it names only.
"""

import json
import re
from pathlib import Path

import pytest
from document_set_fixtures import (
    build_recognising_class,
    describe,
    describe_kind,
    enter_specs,
    write_bytes,
    write_document,
    write_stream,
)

from jsonrag.failures import FixRefused
from jsonrag.loader import DEFAULT_CAPS, CapError, LoadError
from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.validation import CoercionDiagnostic, DocumentRefused

OTHER_KIND = {"x-kind": "Orders", "count": 3}


@pytest.fixture
def specs(tmp_path, monkeypatch):
    enter_specs(tmp_path, monkeypatch)


@pytest.fixture(scope="module")
def pets_retriever(tmp_path_factory):
    """The class whose mapping recognises a document by `x-kind` being `Pets`."""
    return build_recognising_class(tmp_path_factory.mktemp("recognising-mapping"))


def list_missing(message, *parts):
    """The parts a refusal's message leaves out."""
    return [part for part in parts if part not in message]


def write_pair():
    return [
        write_document("pets.json", describe("Pets", "/pets", "adoption desk")),
        write_document("orders.json", describe("Orders", "/orders", "shipping desk")),
    ]


@pytest.mark.parametrize("method", ["get", "expand"])
def test_pointer_without_a_document_name_states_the_form(specs, method):
    retriever = OpenAPI30Retriever(write_pair())
    with pytest.raises(ValueError, match=re.escape("<document>#<pointer>")):
        getattr(retriever, method)("/paths/~1pets/get")


def test_name_the_set_does_not_hold_lists_the_five_closest_names(specs):
    close = [f"pets{number}.json" for number in range(1, 6)]
    documents = [write_document(name, describe("Pets", "/pets", "adoption desk")) for name in close]
    documents.append(write_document("zebra-inventory-archive.json", describe("Zebras", "/zebras", "stable desk")))
    retriever = OpenAPI30Retriever(documents)
    # The error carries the five closest names, so the closest of them is in it whatever its wording.
    with pytest.raises(ValueError, match=re.escape("specs/pets1.json")) as refusal:
        retriever.get("specs/pets.json#/paths/~1pets/get")
    message = str(refusal.value)
    closest = [f"specs/pets{number}.json" for number in range(1, 6)]
    assert (list_missing(message, *closest), "zebra-inventory-archive" in message) == ([], False)


def test_skipped_document_name_says_the_document_was_skipped(specs, pets_retriever):
    documents = [
        write_document("pets.json", describe_kind("Pets", "Pets", "/pets", "adoption desk")),
        write_document("orders.json", OTHER_KIND),
    ]
    retriever = pets_retriever(documents)
    with pytest.raises(ValueError, match="skipped") as refusal:
        retriever.get("specs/orders.json#/count")
    assert list_missing(str(refusal.value), "specs/orders.json") == []


def test_set_with_no_recognised_document_is_refused_with_each_value_found(specs, pets_retriever):
    documents = [
        write_document("orders.json", OTHER_KIND),
        write_document("carts.json", {"x-kind": "Carts", "count": 1}),
    ]
    with pytest.raises(DocumentRefused) as refusal:
        pets_retriever(documents)
    assert list_missing(str(refusal.value), "Orders", "Carts") == []


@pytest.mark.parametrize(
    "give",
    [
        pytest.param(lambda document: write_document("orders.json", document), id="path"),
        pytest.param(json.dumps, id="text"),
    ],
)
def test_unrecognised_document_alone_is_refused(specs, pets_retriever, give):
    document = give(OTHER_KIND)
    # A document alone is refused where a set would skip it; the wording of the refusal is left free.
    with pytest.raises(DocumentRefused):
        pets_retriever(document)


def test_same_path_given_twice_raises_naming_it(specs):
    path = write_document("pets.json", describe("Pets", "/pets", "adoption desk"))
    with pytest.raises(ValueError, match=re.escape("specs/pets.json")):
        OpenAPI30Retriever([path, Path("specs/pets.json")])


def test_empty_list_raises_value_error():
    # The wording of the error is left free: the match asks only for a message that says something.
    with pytest.raises(ValueError, match=r"\S"):
        OpenAPI30Retriever([])


def test_broken_documents_of_a_set_are_all_listed_in_one_refusal(specs):
    wrong_version = {**describe("Stores", "/stores", "adoption fair"), "openapi": "3.1.0"}
    missing_responses = describe("Orders", "/orders", "shipping desk")
    missing_responses["paths"]["/orders"]["get"] = {}
    documents = [
        write_document("pets.json", describe("Pets", "/pets", "adoption desk")),
        write_document("wrong.json", wrong_version),
        write_document("broken.json", missing_responses),
    ]
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(documents)
    named = ("specs/wrong.json", "3.1.0", "specs/broken.json", "'responses' is a required property")
    assert list_missing(str(refusal.value), *named) == []


def test_broken_recognised_document_refuses_a_recognising_set(specs, pets_retriever):
    broken = {**describe_kind("Pets", "Stores", "/stores", "adoption fair"), "openapi": "3.1.0"}
    documents = [
        write_document("pets.json", describe_kind("Pets", "Pets", "/pets", "adoption desk")),
        write_document("orders.json", OTHER_KIND),
        write_document("broken.json", broken),
    ]
    with pytest.raises(DocumentRefused) as refusal:
        pets_retriever(documents)
    assert list_missing(str(refusal.value), "specs/broken.json", "3.1.0") == []


@pytest.mark.parametrize(
    ("name", "content"),
    [
        # Each would say it is of another kind, could it be read: nothing can be, so it is never skipped.
        pytest.param("truncated.json", b'{"x-kind": "Orders", "info": {', id="json"),
        pytest.param("unclosed.yaml", b"x-kind: Orders\npaths: {/pets: [\n", id="yaml"),
    ],
)
def test_unparseable_file_refuses_the_set_naming_it(specs, pets_retriever, name, content):
    documents = [
        write_document("pets.json", describe_kind("Pets", "Pets", "/pets", "adoption desk")),
        write_bytes(name, content),
    ]
    with pytest.raises(LoadError) as refusal:
        pets_retriever(documents)
    assert list_missing(str(refusal.value), name) == []


def write_over_bytes():
    """601 bytes: spaces after a JSON value are allowed, so the size is all a parser could refuse."""
    return write_bytes("over.json", json.dumps(describe("Over", "/over", "over desk")).encode().ljust(601))


def write_over_depth():
    """Nested 30 deep under an extension, where the rest of the document is under 10 deep."""
    document = json.dumps(describe("Over", "/over", "over desk"))
    return write_bytes("over.json", (document[:-1] + ', "x-deep": ' + "[" * 30 + "]" * 30 + "}").encode())


def write_over_aliases():
    """Three alias expansions."""
    text = "openapi: 3.0.3\ninfo: {title: Over, version: 1.0.0}\npaths: {}\nx-shared: &shared {owner: pets-team}\n"
    return write_bytes("over.yaml", (text + "x-all:\n" + "  - *shared\n" * 3).encode())


@pytest.mark.parametrize(
    ("write_over", "arguments", "cap", "limit"),
    [
        pytest.param(write_over_bytes, {"max_bytes": 600}, "bytes", 600, id="bytes"),
        pytest.param(write_over_depth, {"max_depth": 20}, "depth", 20, id="depth"),
        pytest.param(write_over_aliases, {"max_aliases": 2}, "aliases", 2, id="aliases"),
    ],
)
def test_limit_argument_applies_to_each_document_of_a_set(specs, write_over, arguments, cap, limit):
    over = write_over()
    documents = [write_document("pets.json", describe("Pets", "/pets", "adoption desk")), over]
    with pytest.raises(CapError) as refusal:
        OpenAPI30Retriever(documents, **arguments)
    assert (refusal.value.cap, refusal.value.limit, list_missing(str(refusal.value), over.name)) == (cap, limit, [])


def test_documents_at_the_byte_limit_build_though_the_set_is_over_it(specs):
    documents = [
        write_bytes("pets.json", json.dumps(describe("Pets", "/pets", "adoption desk")).encode().ljust(600)),
        write_bytes("orders.json", json.dumps(describe("Orders", "/orders", "shipping desk")).encode().ljust(600)),
    ]
    hits = OpenAPI30Retriever(documents, max_bytes=600).search("desk")
    assert {hit.pointer for hit in hits} == {
        "specs/pets.json#/paths/~1pets/get",
        "specs/orders.json#/paths/~1orders/get",
    }


def test_default_byte_cap_applies_to_each_document_of_a_set(specs):
    large = json.dumps(describe("Large", "/large", "large desk")).encode().ljust(DEFAULT_CAPS.bytes + 1)
    documents = [
        write_document("pets.json", describe("Pets", "/pets", "adoption desk")),
        write_bytes("large.json", large),
    ]
    with pytest.raises(CapError) as refusal:
        OpenAPI30Retriever(documents)
    assert (refusal.value.cap, refusal.value.limit) == ("bytes", DEFAULT_CAPS.bytes)


def test_documents_of_a_stream_each_under_the_byte_limit_build_though_the_stream_is_over_it(specs):
    pets = describe("Pets", "/pets", "adoption desk")
    orders = describe("Orders", "/orders", "shipping desk")
    sizes = [len(json.dumps(document).encode()) for document in (pets, orders)]
    # Room for a separator or a newline around the larger document, and still under the two together.
    limit = max(sizes) + 20
    stream = write_stream("pair.yaml", pets, orders)
    assert stream.stat().st_size > limit
    hits = OpenAPI30Retriever(stream, max_bytes=limit).search("desk")
    assert {hit.pointer.rpartition("#")[2] for hit in hits} == {"/paths/~1pets/get", "/paths/~1orders/get"}


def test_document_of_a_stream_over_the_byte_limit_refuses_the_set_naming_the_stream(specs):
    small = describe("Pets", "/pets", "adoption desk")
    large = describe("Orders", "/orders", "shipping desk " + "x" * 700)
    stream = write_stream("pair.yaml", small, large)
    with pytest.raises(CapError) as refusal:
        OpenAPI30Retriever(stream, max_bytes=600)
    assert (refusal.value.cap, refusal.value.limit, list_missing(str(refusal.value), "specs/pair.yaml")) == (
        "bytes",
        600,
        [],
    )


@pytest.mark.parametrize(
    "first_size", [pytest.param(599, id="a-byte-under"), pytest.param(600, id="exactly-the-limit")]
)
def test_first_document_of_a_stream_at_or_under_the_byte_limit_builds(specs, first_size):
    first = json.dumps(describe("Pets", "/pets", "adoption desk")).encode()
    second = json.dumps(describe("Orders", "/orders", "shipping desk")).encode()
    # The first document is first_size bytes counting its trailing newline; a document of exactly max_bytes is
    # accepted alone, and the limit is for each document of a stream, not for the file.
    stream = write_bytes("pair.yaml", first.ljust(first_size - 1) + b"\n---\n" + second + b"\n")
    hits = OpenAPI30Retriever(stream, max_bytes=600).search("desk")
    assert {hit.pointer.rpartition("#")[2] for hit in hits} == {"/paths/~1pets/get", "/paths/~1orders/get"}


def test_first_document_of_a_stream_one_byte_over_the_byte_limit_refuses_the_set_naming_the_stream(specs):
    first = json.dumps(describe("Pets", "/pets", "adoption desk")).encode()
    second = json.dumps(describe("Orders", "/orders", "shipping desk")).encode()
    stream = write_bytes("pair.yaml", first.ljust(600) + b"\n---\n" + second + b"\n")
    with pytest.raises(CapError) as refusal:
        OpenAPI30Retriever(stream, max_bytes=600)
    assert (refusal.value.cap, refusal.value.limit, list_missing(str(refusal.value), "specs/pair.yaml")) == (
        "bytes",
        600,
        [],
    )


@pytest.mark.parametrize(
    ("tool", "pointer"),
    [
        pytest.param("get", "/paths/~1pets/get", id="get"),
        pytest.param("expand", "/paths/~1pets/get", id="expand"),
    ],
)
def test_method_refuses_a_bare_pointer_on_a_set_and_tool_resolves_one_a_single_document_has_and_misses_on_a_shared_one(
    specs, tool, pointer
):
    # The method still refuses a bare pointer on a set with the form; the tool resolves it loosely: a bare pointer
    # exactly one document of the set has resolves to that document's node, and a bare pointer two or more documents
    # have is a miss, an answer with is_error set.
    retriever = OpenAPI30Retriever(write_pair())
    with pytest.raises(ValueError, match=re.escape("<document>#<pointer>")):
        getattr(retriever, tool)(pointer)
    named = retriever.call_tool(tool, {"pointer": "specs/pets.json#" + pointer}, measured=False, schema=True)
    bare = retriever.call_tool(tool, {"pointer": pointer}, measured=False, schema=True)
    assert (named.is_error, tuple(bare)) == (False, tuple(named))

    write_document("kennel.json", describe("Kennel", "/pets", "kennel desk"))
    shared = OpenAPI30Retriever([Path("specs/pets.json"), Path("specs/kennel.json")])
    held = [
        shared.call_tool(tool, {"pointer": f"specs/{name}#{pointer}"}, measured=False, schema=True).is_error
        for name in ("pets.json", "kennel.json")
    ]
    # Both documents of the second set have a node at the pointer, so the bare pointer is a miss.
    assert held == [False, False]
    assert shared.call_tool(tool, {"pointer": pointer}, measured=False, schema=True).is_error is True


def describe_undecided(title, path, summary, deprecated):
    """A document whose operation says `deprecated` with a text no boolean converts from losslessly.

    `deprecated` is optional, so omitting it removes the failure and adds none: that is the fix the refusal proposes.
    """
    document = describe(title, path, summary)
    document["paths"][path]["get"]["deprecated"] = deprecated
    return document


def write_undecided_pair():
    """Two documents of a set, each broken once at its operation's `deprecated`, with a value of its own."""
    return [
        write_document("pets.json", describe_undecided("Pets", "/pets", "adoption desk", "maybe")),
        write_document("orders.json", describe_undecided("Orders", "/orders", "shipping desk", "rarely")),
    ]


def propose_set_fixes(documents):
    """The failures of the set's one refusal, keyed by the document each names."""
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(documents)
    return {failure.document: failure for failure in refusal.value.failures}


def read_failure(failure):
    """What a failure says about its document: its document, value, count, and its fix's document and value."""
    fix = failure.fix
    return (failure.document, failure.value, failure.count, None if fix is None else (fix.document, fix.value))


def read_set_applications(retriever):
    """(document, pointer within it, original) of every coercion diagnostic, sorted. A diagnostic carries its document's
    name in the field `document`; the pointer is read after any `<document>#`, which a JSON pointer here never holds, so
    it does not matter whether the pointer repeats the name."""
    entries = [entry for entry in retriever.diagnostics if isinstance(entry, CoercionDiagnostic)]
    return sorted((entry.document, entry.pointer.rpartition("#")[2], entry.original) for entry in entries)


def test_set_refusal_lists_each_broken_documents_failure_with_its_document_and_proposed_fix(specs):
    wrong_version = {**describe("Stores", "/stores", "adoption fair"), "openapi": "3.1.0"}
    documents = [
        *write_undecided_pair(),
        write_document("valid.json", describe("Carts", "/carts", "checkout desk")),
        write_document("wrong.json", wrong_version),
    ]
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(documents)
    by_document = {failure.document: failure for failure in refusal.value.failures}
    listed = {name: read_failure(by_document[name]) for name in ("specs/pets.json", "specs/orders.json")}
    assert listed == {
        "specs/pets.json": ("specs/pets.json", "maybe", 1, ("specs/pets.json", "maybe")),
        "specs/orders.json": ("specs/orders.json", "rarely", 1, ("specs/orders.json", "rarely")),
    }
    # The wrong version is in the same refusal. It is read from the message, so how it sits among `failures` is free.
    assert ("specs/valid.json" in by_document, list_missing(str(refusal.value), "specs/wrong.json", "3.1.0")) == (
        False,
        [],
    )


def test_approving_one_documents_fix_leaves_the_other_refused(specs):
    documents = write_undecided_pair()
    proposed = propose_set_fixes(documents)
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(documents, fixes=[proposed["specs/pets.json"].fix])
    assert [read_failure(failure) for failure in refusal.value.failures] == [
        ("specs/orders.json", "rarely", 1, ("specs/orders.json", "rarely")),
    ]


def test_approving_every_documents_fix_builds_the_set_with_one_diagnostic_per_application(specs):
    documents = write_undecided_pair()
    fixes = [failure.fix for failure in propose_set_fixes(documents).values()]
    retriever = OpenAPI30Retriever(documents, fixes=fixes)
    assert read_set_applications(retriever) == [
        ("specs/orders.json", "/paths/~1orders/get/deprecated", "rarely"),
        ("specs/pets.json", "/paths/~1pets/get/deprecated", "maybe"),
    ]


def test_set_fix_that_matches_nothing_is_refused_naming_it(specs):
    documents = [
        write_document("pets.json", describe_undecided("Pets", "/pets", "adoption desk", "maybe")),
        write_document("orders.json", describe("Orders", "/orders", "shipping desk")),
    ]
    fix = propose_set_fixes(documents)["specs/pets.json"].fix
    write_document("pets.json", describe("Pets", "/pets", "adoption desk"))
    with pytest.raises(FixRefused, match="deprecated"):
        OpenAPI30Retriever(documents, fixes=[fix])


def test_set_fix_naming_a_document_the_set_did_not_build_is_refused_naming_it(specs):
    documents = [
        write_document("pets.json", describe_undecided("Pets", "/pets", "adoption desk", "maybe")),
        write_document("orders.json", describe("Orders", "/orders", "shipping desk")),
    ]
    fix = propose_set_fixes(documents)["specs/pets.json"].fix
    others = [documents[1], write_document("carts.json", describe("Carts", "/carts", "checkout desk"))]
    with pytest.raises(FixRefused, match="deprecated"):
        OpenAPI30Retriever(others, fixes=[fix])


def test_set_fixes_passed_with_strict_are_refused_naming_the_fix(specs):
    documents = write_undecided_pair()
    fix = propose_set_fixes(documents)["specs/pets.json"].fix
    with pytest.raises(FixRefused, match="deprecated"):
        OpenAPI30Retriever(documents, strict=True, fixes=[fix])
