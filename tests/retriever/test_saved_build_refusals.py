"""`load` refuses a stale file naming what differs, and a damaged one naming the part, and never builds. No code of the
file runs, so a pickle in place of a part is refused unread.

What a refusal names is fixed and its wording is not, so a case looks for the name alone, in any case, in the message
with the file's own path taken out. Each refusal is raised with an embedder that records its calls, which a build would
make. The files are copies of one saved build, each with one thing changed.
"""

import os
import pickle
import re

import numpy as np
import pytest
from document_set_fixtures import build_recognising_class
from matching_fixtures import RecordingEmbedder
from saved_build_fixtures import (
    MANIFEST,
    PETS_TEXT,
    NamedEmbedder,
    change_manifest,
    read_manifest,
    read_parts,
    rewrite,
)

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.saved_build import SavedBuildRefused

PARTS = [
    "card.txt",
    "diagnostics.json",
    "views.json",
    "vectors.npy",
    "documents/0/document.json",
    "documents/0/graph.json",
    "documents/0/renders.json",
    "documents/0/meta.json",
    "documents/0/leaves.sqlite",
]


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """The saved build of PETS under the named embedder."""
    directory = tmp_path_factory.mktemp("builds")
    built = OpenAPI30Retriever(PETS_TEXT, embedder=NamedEmbedder(), cache_directory=directory / "cache")
    built.save(directory / "pets")
    return directory / "pets"


@pytest.fixture
def copy(tmp_path_factory):
    """Where a test writes its changed file: a path that holds no word a refusal is searched for."""
    return tmp_path_factory.mktemp("copies") / "pets"


@pytest.fixture
def refuse(tmp_path):
    """Load a file that must be refused with no text embedded, and return the message without the file's path."""

    def load(path, retriever_class=OpenAPI30Retriever, embedder=None):
        recording = RecordingEmbedder(NamedEmbedder() if embedder is None else embedder)
        with pytest.raises(SavedBuildRefused) as refusal:
            retriever_class.load(path, embedder=recording, cache_directory=tmp_path / "empty")
        assert recording.calls == []
        return str(refusal.value).replace(str(path), "")

    return load


def names(message, word):
    """Whether the message has the word, in any case, not as a part of another word."""
    return re.search(rf"(?<![a-z]){word}", message, re.IGNORECASE) is not None


def test_file_of_another_format_version_is_refused_naming_the_format(saved, copy, refuse):
    assert names(refuse(change_manifest(saved, copy, format_version=1)), "format")


def test_build_saved_at_format_version_3_is_refused_naming_the_format(saved, copy, refuse):
    # Ticket #192 criterion 1: a saved build written before #182 (format version 3) is refused with the format-version
    # message. The arrangement: the copy carries format version 3 and the build saved now does not.
    old = change_manifest(saved, copy, format_version=3)
    assert (read_manifest(old)["format_version"], read_manifest(saved)["format_version"] != 3) == (3, True)
    assert names(refuse(old), "format")


def test_file_of_another_jsonrag_version_is_refused_naming_it(saved, copy, refuse):
    # Versions are compared exactly while the version is below 1.0: a post-release of the same version differs.
    installed = read_manifest(saved)["jsonrag_version"]
    assert names(refuse(change_manifest(saved, copy, jsonrag_version=f"{installed}.post1")), "jsonrag")


def test_file_loaded_by_a_class_of_another_mapping_is_refused_naming_the_mapping(saved, refuse, tmp_path):
    message = refuse(saved, retriever_class=build_recognising_class(tmp_path))
    assert (names(message, "mapping"), names(message, "metaschema")) == (True, False)


def test_file_loaded_by_a_class_of_another_metaschema_is_refused_naming_the_metaschema(saved, refuse):
    metaschema = {**OpenAPI30Retriever.metaschema, "description": "Another text."}
    other = type("OtherRetriever", (OpenAPI30Retriever,), {"metaschema": metaschema})
    message = refuse(saved, retriever_class=other)
    assert (names(message, "metaschema"), names(message, "mapping")) == (True, False)


@pytest.mark.parametrize(
    ("identity", "differing"),
    [
        pytest.param({"model": "toy/another-encoder"}, "(embedder|model)", id="model"),
        pytest.param({"revision": "3" * 40}, "(embedder|revision)", id="revision"),
    ],
)
def test_file_loaded_with_another_embedder_is_refused_naming_what_differs(saved, refuse, identity, differing):
    assert names(refuse(saved, embedder=NamedEmbedder(**identity)), differing)


def test_file_of_another_embedder_than_the_default_is_refused_when_none_is_passed(saved):
    # The default embedder is the hash embedder here (tests/conftest.py), whose model is toy/hash-embedder.
    with pytest.raises(SavedBuildRefused, match="(?i)embedder|model"):
        OpenAPI30Retriever.load(saved)


@pytest.mark.parametrize("part", [MANIFEST, *PARTS])
def test_file_with_a_part_missing_is_refused_naming_it(saved, copy, refuse, part):
    assert part in refuse(rewrite(saved, copy, {part: None}, rehash=False))


@pytest.mark.parametrize("part", PARTS)
def test_file_with_a_part_whose_sha256_differs_is_refused_naming_it(saved, copy, refuse, part):
    # A trailing space leaves JSON, text, .npy and SQLite readable, so the hash alone tells.
    content = read_parts(saved)[part] + b" "
    assert part in refuse(rewrite(saved, copy, {part: content}, rehash=False))


@pytest.mark.parametrize("part", ["card.txt", "vectors.npy", "documents/0/leaves.sqlite"])
def test_file_with_a_byte_changed_on_disk_is_refused_naming_the_part(saved, copy, refuse, part):
    # The parts are stored, so the part's bytes are in the file as they are, and the zip's own checksum fails too.
    whole, content = saved.read_bytes(), read_parts(saved)[part]
    last = whole.index(content) + len(content) - 1
    copy.write_bytes(whole[:last] + bytes([whole[last] ^ 1]) + whole[last + 1 :])
    assert part in refuse(copy)


@pytest.mark.parametrize(
    ("part", "content"),
    [
        pytest.param("card.txt", b"\xff\xfe\xff", id="text-that-is-not-utf-8"),
        pytest.param("views.json", b"[", id="json-cut-short"),
        pytest.param("documents/0/graph.json", b"[", id="json-of-a-document-cut-short"),
        pytest.param("vectors.npy", b"not an array", id="no-npy"),
        pytest.param("vectors.npy", b"", id="empty-npy"),
        pytest.param("documents/0/leaves.sqlite", b"not a database" * 100, id="no-sqlite-image"),
    ],
)
def test_unreadable_part_is_refused_by_name_when_its_sha256_matches(saved, copy, refuse, part, content):
    assert part in refuse(rewrite(saved, copy, {part: content}, rehash=True))


def test_unreadable_manifest_is_refused_by_name(saved, copy, refuse):
    assert MANIFEST in refuse(rewrite(saved, copy, {MANIFEST: b"{"}, rehash=False))


@pytest.mark.parametrize(
    "kept",
    [
        pytest.param(0, id="empty-file"),
        pytest.param(1000, id="file-cut-short"),
    ],
)
def test_file_that_is_no_whole_zip_is_refused(saved, copy, refuse, kept):
    # No part can be named, since the list of a zip's parts is at its end.
    copy.write_bytes(saved.read_bytes()[:kept])
    assert refuse(copy).strip() != ""


class MakesDirectory:
    """Unpickling one makes the directory, so the directory says whether the pickle was read."""

    def __init__(self, path):
        self.path = path

    def __reduce__(self):
        return (os.mkdir, (str(self.path),))


@pytest.mark.parametrize("form", ["npy-of-objects", "bare-pickle"])
def test_pickle_in_place_of_the_vectors_is_refused_and_never_run(saved, copy, refuse, tmp_path, form):
    made = tmp_path / "made-by-the-pickle"
    source = tmp_path / "objects.npy"
    np.save(source, np.array([MakesDirectory(made)], dtype=object), allow_pickle=True)
    content = {"npy-of-objects": source.read_bytes(), "bare-pickle": pickle.dumps(MakesDirectory(made))}[form]
    message = refuse(rewrite(saved, copy, {"vectors.npy": content}, rehash=True))
    assert ("vectors.npy" in message, made.exists()) == (True, False)
