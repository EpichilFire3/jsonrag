"""The file `save` writes: its parts, its manifest, and what it leaves at the target when it is stopped or refused (MVP
spec, Behaviour 18, 19 and 21, Addendum 1 requirement 52, Addendum 5 requirement 66, Failure 44).

The layout of the parts is the one the module docstring of `jsonrag.saved_build` fixes, since the spec leaves it to the
build. A stopped save is a real one: a child process whose files may not grow past 64 KiB saves a build of over 200 KB,
so the system stops the write in the middle, either by killing the process or by failing the write.
"""

import io
import json
import re
import signal
import subprocess
import sys
import zipfile
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from document_set_fixtures import describe, enter_specs, write_document
from saved_build_fixtures import (
    LIST_PETS,
    MANIFEST,
    MODEL,
    PET,
    PETS_TEXT,
    QUERY,
    REVISION,
    NamedEmbedder,
    hash_bytes,
    read_manifest,
    read_parts,
)
from test_matching_build import EmbedOnly

from jsonrag.openapi_retrievers import OpenAPI30Retriever
from jsonrag.saved_build import SavedBuildRefused
from jsonrag.validation import DocumentRefused

SHARED_PARTS = {"manifest.json", "card.txt", "diagnostics.json", "views.json", "vectors.npy"}
FIRST_DOCUMENT = {
    "documents/0/document.json",
    "documents/0/graph.json",
    "documents/0/renders.json",
    "documents/0/meta.json",
    "documents/0/leaves.sqlite",
}
SECOND_DOCUMENT = {
    "documents/1/document.json",
    "documents/1/graph.json",
    "documents/1/renders.json",
    "documents/1/meta.json",
    "documents/1/leaves.sqlite",
}
SHA256 = re.compile(r"[0-9a-f]{64}")

# Builds a document of over 200 KB, then saves it with the file size limited to 64 KiB. SIG_DFL has the system kill the
# process at the limit; SIG_IGN has the write fail with an OSError.
SAVE_PAST_THE_FILE_SIZE_LIMIT = """
import json, resource, signal, sys
from pathlib import Path
helpers, target, cache, handler = sys.argv[1:]
sys.path.insert(0, helpers)
from saved_build_fixtures import PETS, NamedEmbedder
from jsonrag.openapi_retrievers import OpenAPI30Retriever
document = json.dumps({**PETS, "x-padding": ["hello " * 20] * 2000})
retriever = OpenAPI30Retriever(document, embedder=NamedEmbedder(), cache_directory=Path(cache))
print("built", flush=True)
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
resource.setrlimit(resource.RLIMIT_FSIZE, (65536, 65536))
signal.signal(signal.SIGXFSZ, getattr(signal, handler))
retriever.save(target)
"""


@pytest.fixture(scope="module")
def pets(tmp_path_factory):
    """PETS built with the named embedder, and its saved build."""
    directory = tmp_path_factory.mktemp("pets")
    retriever = OpenAPI30Retriever(PETS_TEXT, embedder=NamedEmbedder(), cache_directory=directory / "cache")
    retriever.save(directory / "saved")
    return SimpleNamespace(retriever=retriever, path=directory / "saved")


@pytest.fixture
def specs(tmp_path, monkeypatch):
    enter_specs(tmp_path, monkeypatch)


def write_pair():
    return [
        write_document("pets.json", describe("Pets", "/pets", "adoption desk")),
        write_document("orders.json", describe("Orders", "/orders", "shipping desk")),
    ]


def save(document, path, **arguments):
    """The manifest of a saved build of the document, built with the arguments given."""
    OpenAPI30Retriever(document, **arguments).save(path)
    return read_manifest(path)


def test_saved_build_of_one_document_has_the_parts_of_the_layout(pets):
    assert set(read_parts(pets.path)) == SHARED_PARTS | FIRST_DOCUMENT


def test_saved_build_of_a_set_has_the_parts_of_each_document_once(specs, tmp_path):
    OpenAPI30Retriever(write_pair()).save(tmp_path / "saved")
    with zipfile.ZipFile(tmp_path / "saved") as archive:
        assert sorted(archive.namelist()) == sorted(SHARED_PARTS | FIRST_DOCUMENT | SECOND_DOCUMENT)


def test_every_part_is_stored_without_compression(pets):
    with zipfile.ZipFile(pets.path) as archive:
        assert {entry.filename: entry.compress_type for entry in archive.infolist()} == dict.fromkeys(
            SHARED_PARTS | FIRST_DOCUMENT, zipfile.ZIP_STORED
        )


def test_vectors_are_a_plain_npy_of_one_normalised_row_per_view_text(pets):
    parts = read_parts(pets.path)
    views = json.loads(parts["views.json"])
    # allow_pickle=False refuses an array of Python objects, the one form of .npy that holds a pickle.
    vectors = np.load(io.BytesIO(parts["vectors.npy"]), allow_pickle=False)
    # PETS has three operations, and the named embedder gives eight dimensions.
    assert (len(views), vectors.shape, vectors.dtype) == (3, (sum(len(texts) for texts in views), 8), np.float32)
    assert np.linalg.norm(vectors, axis=1) == pytest.approx(np.ones(len(vectors)), abs=1e-5)


def test_leaf_table_is_an_sqlite_database_image(pets):
    # The first 16 bytes of every SQLite 3 database file (sqlite.org/fileformat.html).
    assert read_parts(pets.path)["documents/0/leaves.sqlite"][:16] == b"SQLite format 3\x00"


def test_document_is_saved_as_it_was_coerced(pets):
    operation = json.loads(read_parts(pets.path)["documents/0/document.json"])["paths"]["/pets"]["get"]
    assert ("cache" in operation, operation["parameters"][0]["required"]) == (False, False)


@pytest.mark.parametrize("summary", [b"List every pet", b"Add a pet", b"List every owner"])
def test_file_holds_the_default_render_of_every_primary_unit(pets, summary):
    assert summary in read_parts(pets.path)["documents/0/renders.json"]


@pytest.mark.parametrize(
    ("call", "arguments"),
    [
        pytest.param("retrieve", {"query": QUERY, "budget": 400}, id="shares-and-stubs"),
        pytest.param("expand", {"pointer": LIST_PETS, "depth": 1}, id="expansion-of-a-unit"),
        pytest.param("get", {"pointer": PET}, id="render-of-a-node-that-is-no-unit"),
        pytest.param("search", {"keyword": "owner"}, id="hits"),
        pytest.param("call_tool", {"name": "find_operations", "arguments": {"query": QUERY}}, id="measured-tool"),
    ],
)
def test_file_saved_after_a_query_is_the_file_saved_before_it(tmp_path, call, arguments):
    retriever = OpenAPI30Retriever(PETS_TEXT)
    retriever.save(tmp_path / "before")
    getattr(retriever, call)(**arguments)
    retriever.save(tmp_path / "after")
    assert read_parts(tmp_path / "after") == read_parts(tmp_path / "before")


def test_manifest_records_format_version_1_and_the_package_version(pets):
    manifest = read_manifest(pets.path)
    assert (manifest["format_version"], manifest["jsonrag_version"]) == (1, version("jsonrag"))


def test_manifest_records_a_hash_of_the_mapping_and_another_of_the_metaschema(pets):
    manifest = read_manifest(pets.path)
    hashes = {manifest["mapping_sha256"], manifest["metaschema_sha256"]}
    assert (len(hashes), [value for value in hashes if not SHA256.fullmatch(value)]) == (2, [])


def test_manifest_records_the_embedders_model_and_revision(pets):
    assert read_manifest(pets.path)["embedder"] == {"model": MODEL, "revision": REVISION}


def test_manifest_records_the_name_and_sha256_of_every_other_part(pets):
    parts = read_parts(pets.path)
    recorded = {record["name"]: record["sha256"] for record in read_manifest(pets.path)["parts"]}
    assert recorded == {name: hash_bytes(content) for name, content in parts.items() if name != MANIFEST}


def test_manifest_records_the_name_and_sha256_of_each_document_in_order(specs, tmp_path):
    documents = write_pair()
    expected = [
        ("specs/pets.json", hash_bytes(documents[0].read_bytes())),
        ("specs/orders.json", hash_bytes(documents[1].read_bytes())),
    ]
    manifest = save(documents, tmp_path / "saved")
    assert [(record["name"], record["sha256"]) for record in manifest["documents"]] == expected


def test_manifest_records_the_sha256_of_a_document_given_as_text(pets):
    # The spec does not say how a document given alone as text is named.
    assert [record["sha256"] for record in read_manifest(pets.path)["documents"]] == [hash_bytes(PETS_TEXT.encode())]


def test_manifest_records_the_default_arguments_of_the_build(pets):
    assert read_manifest(pets.path)["build"] == {
        "strict": False,
        "fixes": [],
        "max_bytes": 56_826_552,
        "max_depth": 104,
        "max_aliases": 10_000,
        "max_units": 13_524,
    }


@pytest.mark.parametrize(
    ("argument", "value"),
    [
        pytest.param("strict", True, id="strict"),
        pytest.param("max_bytes", 1_000_000, id="byte-limit"),
        pytest.param("max_depth", 50, id="depth-limit"),
        pytest.param("max_aliases", 7, id="alias-limit"),
        # Addendum 1, Verification: "A saved build made with a raised `max_units` records that value in its manifest."
        pytest.param("max_units", 20_000, id="raised-units-limit"),
    ],
)
def test_manifest_records_the_argument_the_build_was_given(tmp_path, argument, value):
    document = json.dumps(describe("Pets", "/pets", "adoption desk"))
    assert save(document, tmp_path / "saved", **{argument: value})["build"][argument] == value


def test_manifest_records_the_approved_fixes(specs, tmp_path):
    # No boolean converts from "maybe", so the refusal proposes a fix (generalization spec, Behaviour 16).
    document = describe("Pets", "/pets", "adoption desk")
    document["paths"]["/pets"]["get"]["deprecated"] = "maybe"
    documents = [write_document("pets.json", document)]
    with pytest.raises(DocumentRefused) as refusal:
        OpenAPI30Retriever(documents)
    manifest = save(documents, tmp_path / "saved", fixes=[failure.fix for failure in refusal.value.failures])
    assert [(fix["document"], fix["value"]) for fix in manifest["build"]["fixes"]] == [("specs/pets.json", "maybe")]


def test_save_takes_the_path_as_text(pets, tmp_path):
    pets.retriever.save(str(tmp_path / "saved"))
    assert read_parts(tmp_path / "saved") == read_parts(pets.path)


def test_save_leaves_nothing_but_the_file_beside_the_target(pets, tmp_path):
    pets.retriever.save(tmp_path / "saved")
    assert [path.name for path in tmp_path.iterdir()] == ["saved"]


def test_save_to_an_existing_file_is_refused_and_leaves_it_as_it_is(pets, tmp_path):
    target = tmp_path / "saved"
    target.write_bytes(b"another file")
    with pytest.raises(FileExistsError):
        pets.retriever.save(target)
    assert target.read_bytes() == b"another file"


def test_save_to_an_existing_directory_is_refused_and_leaves_it_empty(pets, tmp_path):
    target = tmp_path / "saved"
    target.mkdir()
    with pytest.raises(FileExistsError):
        pets.retriever.save(target)
    assert list(target.iterdir()) == []


@pytest.mark.parametrize(
    ("embedder", "missing"),
    [
        pytest.param(NamedEmbedder(model=None), ["model"], id="no-model"),
        pytest.param(NamedEmbedder(revision=None), ["revision"], id="no-revision"),
        pytest.param(EmbedOnly(), ["model", "revision"], id="neither"),
    ],
)
def test_save_without_an_embedder_identity_is_refused_naming_what_is_missing(tmp_path, embedder, missing):
    retriever = OpenAPI30Retriever(PETS_TEXT, embedder=embedder)
    with pytest.raises(SavedBuildRefused) as refusal:
        retriever.save(tmp_path / "saved")
    message = str(refusal.value).replace(str(tmp_path), "").lower()
    assert [word for word in ("model", "revision") if word in message] == missing
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("handler", "returncode"),
    [
        pytest.param("SIG_DFL", -signal.SIGXFSZ, id="process-killed"),
        pytest.param("SIG_IGN", 1, id="write-failed"),
    ],
)
def test_save_stopped_part_way_leaves_no_file_at_the_target(tmp_path, handler, returncode):
    target = tmp_path / "saved"
    arguments = [str(Path(__file__).parent), str(target), str(tmp_path / "cache"), handler]
    completed = subprocess.run(
        [sys.executable, "-c", SAVE_PAST_THE_FILE_SIZE_LIMIT, *arguments], capture_output=True, text=True, check=False
    )
    assert (completed.stdout.strip(), completed.returncode) == ("built", returncode), completed.stderr
    assert not target.exists()
