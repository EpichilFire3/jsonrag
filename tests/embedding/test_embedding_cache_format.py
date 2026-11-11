"""The embedding cache's one on-disk format, which the local embedder, the HTTP embedder and the GPU
cache filler all write: numpy shards plus one JSONL manifest per model revision, each manifest line
an embedding cache entry carrying that contract's schema_version, in a directory outside version
control that the cache is given and writes nothing outside of (.spec/p1-harness-core.md,
requirement 18; ticket criterion 6).

A revision's manifest and shards share one directory, so a manifest line's shard is read from the
manifest's own directory. A directory inside a git checkout that does not ignore it is under version
control and refused; the version-control tests build their checkout in the test's temporary
directory, which lies outside any checkout.
"""

import json
import subprocess

import numpy as np
import pytest

from jsonrag.contracts import EmbeddingCacheEntry
from jsonrag.embedding_cache import FileEmbeddingCache, embed_cached
from jsonrag.protocols import CacheKey

BGE_SMALL_MODEL = "BAAI/bge-small-en-v1.5"
PINNED_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
OTHER_REVISION = "0123456789abcdef0123456789abcdef01234567"

SHA256_EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
SHA256_HELLO_WORLD = "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"

HELLO_WORLD_DOCUMENT = CacheKey(
    model=BGE_SMALL_MODEL, revision=PINNED_REVISION, input_mode="document", sha256=SHA256_HELLO_WORLD
)
EMPTY_DOCUMENT = CacheKey(model=BGE_SMALL_MODEL, revision=PINNED_REVISION, input_mode="document", sha256=SHA256_EMPTY)
HELLO_WORLD_QUERY = CacheKey(
    model=BGE_SMALL_MODEL, revision=PINNED_REVISION, input_mode="query", sha256=SHA256_HELLO_WORLD
)
HELLO_WORLD_OTHER_REVISION = CacheKey(
    model=BGE_SMALL_MODEL, revision=OTHER_REVISION, input_mode="document", sha256=SHA256_HELLO_WORLD
)


def read_manifest_lines(root) -> list:
    """Every line of every JSONL manifest under the cache directory, parsed, with its manifest path."""
    return [
        (manifest, json.loads(line))
        for manifest in sorted(root.rglob("*.jsonl"))
        for line in manifest.read_text(encoding="utf-8").splitlines()
    ]


@pytest.fixture
def filled_cache_root(cache_root):
    """Three puts: two pinned-revision keys in document mode, then one in query mode, then one key of
    another revision."""
    cache = FileEmbeddingCache(cache_root)
    cache.put(
        [HELLO_WORLD_DOCUMENT, EMPTY_DOCUMENT],
        np.array([[0.5, 0.25, 0.125], [1.0, 0.0, -0.5]], dtype=np.float32),
    )
    cache.put([HELLO_WORLD_QUERY], np.array([[0.25, 0.5, 0.125]], dtype=np.float32))
    cache.put([HELLO_WORLD_OTHER_REVISION], np.array([[0.125, 0.25, 0.5]], dtype=np.float32))
    return cache_root


def test_cache_directory_holds_one_jsonl_manifest_per_model_revision(filled_cache_root):
    revisions_per_manifest = sorted(
        sorted({json.loads(line)["revision"] for line in manifest.read_text(encoding="utf-8").splitlines()})
        for manifest in filled_cache_root.rglob("*.jsonl")
    )
    assert revisions_per_manifest == [[OTHER_REVISION], [PINNED_REVISION]]


def test_cache_manifest_lines_carry_the_embedding_cache_entry_schema_version(filled_cache_root):
    declared = EmbeddingCacheEntry.model_fields["schema_version"].default
    versions = {line["schema_version"] for _, line in read_manifest_lines(filled_cache_root)}
    assert versions == {declared}


def test_cache_manifest_lines_are_entries_addressing_each_vector_put_once(filled_cache_root):
    entries = [EmbeddingCacheEntry.model_validate(line) for _, line in read_manifest_lines(filled_cache_root)]
    addresses = sorted((entry.model, entry.revision, entry.input_mode, entry.sha256) for entry in entries)
    assert addresses == sorted(
        [
            tuple(HELLO_WORLD_DOCUMENT),
            tuple(EMPTY_DOCUMENT),
            tuple(HELLO_WORLD_QUERY),
            tuple(HELLO_WORLD_OTHER_REVISION),
        ]
    )


def test_cache_manifest_entry_names_the_numpy_shard_and_row_holding_its_vector(filled_cache_root):
    stored = {
        (line["revision"], line["input_mode"], line["sha256"]): np.load(manifest.parent / line["shard"])[
            line["row"]
        ].tolist()
        for manifest, line in read_manifest_lines(filled_cache_root)
    }
    assert stored == {
        (PINNED_REVISION, "document", SHA256_HELLO_WORLD): [0.5, 0.25, 0.125],
        (PINNED_REVISION, "document", SHA256_EMPTY): [1.0, 0.0, -0.5],
        (PINNED_REVISION, "query", SHA256_HELLO_WORLD): [0.25, 0.5, 0.125],
        (OTHER_REVISION, "document", SHA256_HELLO_WORLD): [0.125, 0.25, 0.5],
    }


def test_cache_writes_nothing_outside_the_directory_it_is_given(tmp_path, cache_root, monkeypatch):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    FileEmbeddingCache(cache_root).put([HELLO_WORLD_DOCUMENT], np.array([[0.5, 0.25, 0.125]], dtype=np.float32))
    beside_and_in_the_working_directory = [
        sorted(path.name for path in tmp_path.iterdir()),
        sorted(elsewhere.iterdir()),
    ]
    assert beside_and_in_the_working_directory == [["elsewhere", "embedding-cache"], []]


def init_git_checkout(directory):
    """A fresh git checkout at directory, built by the test."""
    subprocess.run(["git", "init", "-q", str(directory)], check=True, capture_output=True)
    return directory


@pytest.fixture
def root_inside_a_checkout(tmp_path):
    """A directory inside a git checkout that does not ignore it."""
    checkout = init_git_checkout(tmp_path / "checkout")
    root = checkout / "vectors"
    root.mkdir()
    return root


@pytest.fixture
def root_the_checkout_ignores(tmp_path):
    """A directory inside a git checkout whose .gitignore names it."""
    checkout = init_git_checkout(tmp_path / "checkout")
    (checkout / ".gitignore").write_text("vectors/\n", encoding="utf-8")
    root = checkout / "vectors"
    root.mkdir()
    return root


def test_cache_refuses_a_directory_inside_a_git_checkout_that_does_not_ignore_it(root_inside_a_checkout):
    with pytest.raises(ValueError):
        FileEmbeddingCache(root_inside_a_checkout)


@pytest.mark.parametrize(
    "root_fixture",
    [
        pytest.param("root_the_checkout_ignores", id="ignored-by-its-checkout"),
        pytest.param("cache_root", id="outside-any-checkout"),
    ],
)
def test_cache_accepts_a_directory_outside_version_control(root_fixture, request):
    root = request.getfixturevalue(root_fixture)
    FileEmbeddingCache(root).put([HELLO_WORLD_DOCUMENT], np.array([[0.5, 0.25, 0.125]], dtype=np.float32))
    rows = FileEmbeddingCache(root).get([HELLO_WORLD_DOCUMENT])
    assert [np.asarray(row).tolist() for row in rows] == [[0.5, 0.25, 0.125]]


def test_local_embedder_vectors_land_in_the_cache_under_their_content_address(
    bge_small_at_pinned_revision, cache_root
):
    embed_cached(bge_small_at_pinned_revision, FileEmbeddingCache(cache_root), ["hello world"], "document")
    addresses = [
        (line["model"], line["revision"], line["input_mode"], line["sha256"])
        for _, line in read_manifest_lines(cache_root)
    ]
    assert addresses == [(BGE_SMALL_MODEL, PINNED_REVISION, "document", SHA256_HELLO_WORLD)]
