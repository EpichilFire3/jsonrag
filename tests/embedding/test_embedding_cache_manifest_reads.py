"""The embedding cache reads a revision's manifest once, not on every lookup, keeps what it read
current as entries are put, and refuses a manifest that fails validation as it always has: an entry at
another major contract version, or at any 0.x version, is refused with both versions named, and an
entry that breaks the embedding cache entry contract is refused too (ticket #76;
.spec/p1-harness-core.md, requirements 10, 11, 18, 45 and 46).

"Parsed once" is observed at the cache itself. After the first lookup the test overwrites the manifest
with as many bytes of nonsense as it held and gives it back its access and modification times; a cache
that parses the manifest again on a later lookup then refuses or misses, and one that answers from its
first read returns the vector. No parser call is counted and nothing is timed.

The refusal tests write their manifest by hand, in the layout FileEmbeddingCache documents
(<root>/<model>/<revision>/ holding manifest.jsonl and shard-<id>.npy), with a model id that has no
slash in it; each line is an embedding cache entry with all seven fields. A put would leave the entry
in any index the cache keeps for the directory, and the hand-edited line would never be met.

Keys are built by hand from requirement 18's definition, with the published sha256 digests of the
texts' UTF-8 bytes. Every vector is a literal row whose values are exact in float32.

Other writers write this one format too (requirement 18), and behaviour stays the same (ticket #76), so a
manifest another writer replaces wholesale after the cache's first read is read as it now stands by the
same instance: served when it is valid, refused when it is not. A replacement that changes the size keeps
the original access and modification times, and one of the same size is given a modification time one
second later, so each case changes one thing a reader can see and nothing sleeps. A manifest whose last
line has no newline is read whole: the line is served when valid and refused when not.
"""

import json
import os

import numpy as np
import pytest
from pydantic import ValidationError

from jsonrag.embedding_cache import MANIFEST, FileEmbeddingCache, embed_cached
from jsonrag.protocols import CacheKey, Embedder

TOY_MODEL = "toy-table-embedder"
REVISION_A = "1111111111111111111111111111111111111111"
REVISION_B = "2222222222222222222222222222222222222222"
CODE_VERSION = "1.0.0"
SHARD = "shard-hand-written.npy"
# The other writer's shard: a new name of the same length, so a line naming it is as long as one naming SHARD.
SHARD_REPLACED = "shard-hand-replace.npy"
ONE_SECOND_NS = 1_000_000_000

SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
SHA256_HELLO = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
SHA256_HELLO_WORLD = "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"

HELLO_WORLD = CacheKey(model=TOY_MODEL, revision=REVISION_A, input_mode="document", sha256=SHA256_HELLO_WORLD)
ABC = CacheKey(model=TOY_MODEL, revision=REVISION_A, input_mode="document", sha256=SHA256_ABC)
HELLO = CacheKey(model=TOY_MODEL, revision=REVISION_A, input_mode="document", sha256=SHA256_HELLO)
HELLO_WORLD_QUERY = CacheKey(model=TOY_MODEL, revision=REVISION_A, input_mode="query", sha256=SHA256_HELLO_WORLD)
HELLO_WORLD_REVISION_B = CacheKey(
    model=TOY_MODEL, revision=REVISION_B, input_mode="document", sha256=SHA256_HELLO_WORLD
)

ROW_HELLO_WORLD = [0.5, 0.25, 0.125]
ROW_ABC = [0.0, 0.0, 1.0]
ROW_HELLO_WORLD_REVISION_B = [0.125, 0.25, 0.5]
ROW_HELLO = [1.0, 0.5, 0.25]

# The first embedder's rows and a second embedder's, so a vector's origin shows.
FIRST_ROWS = {"hello": [1.0, 0.0, 0.0], "abc": [0.0, 0.0, 1.0]}
SECOND_ROWS = {"hello": [-1.0, 0.0, 0.0], "abc": [0.0, 0.0, -1.0]}


class _TableEmbedder(Embedder):
    """An experiment-variant embedder at REVISION_A: the table's row for each document text, and a record
    of every call's texts, because requirement 18 states "no model call is made" as behaviour. A text
    outside the table is an error. aembed is the contract's default."""

    def __init__(self, rows: dict[str, list[float]]) -> None:
        self._rows = rows
        self.calls: list[list[str]] = []

    @property
    def model(self) -> str:
        return TOY_MODEL

    @property
    def revision(self) -> str:
        return REVISION_A

    @property
    def input_limit(self) -> int:
        return 512

    def count_tokens(self, texts, mode):
        return [len(text.split()) + 2 for text in texts]

    def embed(self, texts, mode):
        self.calls.append(list(texts))
        return np.array([self._rows[text] for text in texts], dtype=np.float32).reshape(len(texts), 3)


def as_lists(rows) -> list:
    """Each row the cache returned as a list of floats; a miss stays None."""
    return [np.asarray(row).tolist() for row in rows]


def put_rows(root, keys, rows) -> None:
    """Fill the directory through a cache of its own, before the cache under test opens it."""
    FileEmbeddingCache(root).put(keys, np.array(rows, dtype=np.float32))


def entry(sha256, row, /, *, without=(), **changes) -> dict:
    """One manifest line at the code's version for a REVISION_A document text in SHARD, with the changes
    given and without the fields named. The sha256 and the row are positional-only, so a change may
    override the row by keyword."""
    fields = {
        "schema_version": CODE_VERSION,
        "model": TOY_MODEL,
        "revision": REVISION_A,
        "input_mode": "document",
        "sha256": sha256,
        "shard": SHARD,
        "row": row,
        **changes,
    }
    return {name: value for name, value in fields.items() if name not in without}


def write_revision(root, revision, lines, rows, *, shard=SHARD, ending="\n") -> None:
    """Write one revision's directory by hand, or over the one there: the shard holding the rows and a
    manifest of the lines, one per line, the last followed by the ending."""
    directory = root / TOY_MODEL / revision
    directory.mkdir(parents=True, exist_ok=True)
    np.save(directory / shard, np.array(rows, dtype=np.float32))
    (directory / MANIFEST).write_text("\n".join(json.dumps(line) for line in lines) + ending, encoding="utf-8")


# The manifest is parsed once.


@pytest.mark.parametrize(
    ("asked", "expected"),
    [
        pytest.param(HELLO_WORLD, ROW_HELLO_WORLD, id="the-key-asked-first"),
        pytest.param(ABC, ROW_ABC, id="another-key-in-the-manifest"),
        pytest.param(HELLO, None, id="a-key-the-manifest-lacks"),
    ],
)
def test_cache_answers_a_later_lookup_without_parsing_the_manifest_again(cache_root, asked, expected):
    put_rows(cache_root, [HELLO_WORLD, ABC], [ROW_HELLO_WORLD, ROW_ABC])
    cache = FileEmbeddingCache(cache_root)
    cache.get([HELLO_WORLD])
    (manifest,) = sorted(cache_root.rglob(MANIFEST))
    before = manifest.stat()
    manifest.write_bytes(b"x" * (before.st_size - 1) + b"\n")
    os.utime(manifest, ns=(before.st_atime_ns, before.st_mtime_ns))
    rows = cache.get([asked])
    assert as_lists(rows) == [expected]


# What is read stays current as entries are put.


def test_cache_finds_an_entry_it_put_after_reading_the_manifest(cache_root):
    put_rows(cache_root, [HELLO_WORLD], [ROW_HELLO_WORLD])
    cache = FileEmbeddingCache(cache_root)
    cache.get([HELLO_WORLD])
    cache.put([ABC], np.array([ROW_ABC], dtype=np.float32))
    rows = cache.get([ABC])
    assert as_lists(rows) == [ROW_ABC]


def test_cache_finds_an_entry_it_put_into_a_revision_it_first_found_no_manifest_for(cache_root):
    cache = FileEmbeddingCache(cache_root)
    cache.get([HELLO_WORLD])
    cache.put([HELLO_WORLD], np.array([ROW_HELLO_WORLD], dtype=np.float32))
    rows = cache.get([HELLO_WORLD])
    assert as_lists(rows) == [ROW_HELLO_WORLD]


def test_cache_keeps_an_entry_put_under_another_revision_after_the_read_apart_from_the_same_text_read_before(
    cache_root,
):
    put_rows(cache_root, [HELLO_WORLD], [ROW_HELLO_WORLD])
    cache = FileEmbeddingCache(cache_root)
    cache.get([HELLO_WORLD])
    cache.put([HELLO_WORLD_REVISION_B], np.array([ROW_HELLO_WORLD_REVISION_B], dtype=np.float32))
    rows = cache.get([HELLO_WORLD, HELLO_WORLD_REVISION_B])
    assert as_lists(rows) == [ROW_HELLO_WORLD, ROW_HELLO_WORLD_REVISION_B]


def test_cache_serves_entries_read_before_a_put_beside_the_entry_put_after_it(cache_root):
    put_rows(cache_root, [HELLO_WORLD], [ROW_HELLO_WORLD])
    cache = FileEmbeddingCache(cache_root)
    cache.get([HELLO_WORLD])
    cache.put([ABC], np.array([ROW_ABC], dtype=np.float32))
    rows = cache.get([ABC, HELLO_WORLD])
    assert as_lists(rows) == [ROW_ABC, ROW_HELLO_WORLD]


def test_entry_put_after_the_manifest_was_read_is_found_by_a_fresh_cache_on_the_directory(cache_root):
    put_rows(cache_root, [HELLO_WORLD], [ROW_HELLO_WORLD])
    cache = FileEmbeddingCache(cache_root)
    cache.get([HELLO_WORLD])
    cache.put([ABC], np.array([ROW_ABC], dtype=np.float32))
    rows = FileEmbeddingCache(cache_root).get([ABC])
    assert as_lists(rows) == [ROW_ABC]


def test_entry_put_after_the_manifest_was_read_is_a_manifest_line_carrying_the_entry_schema_version(cache_root):
    put_rows(cache_root, [HELLO_WORLD], [ROW_HELLO_WORLD])
    cache = FileEmbeddingCache(cache_root)
    cache.get([HELLO_WORLD])
    cache.put([ABC], np.array([ROW_ABC], dtype=np.float32))
    (manifest,) = sorted(cache_root.rglob(MANIFEST))
    lines = [json.loads(text) for text in manifest.read_text(encoding="utf-8").splitlines()]
    assert sorted((line["sha256"], line["schema_version"]) for line in lines) == [
        (SHA256_HELLO_WORLD, "1.0.0"),
        (SHA256_ABC, "1.0.0"),
    ]


@pytest.mark.parametrize(
    "asked",
    [
        pytest.param(HELLO_WORLD_REVISION_B, id="other-revision"),
        pytest.param(HELLO_WORLD_QUERY, id="other-input-mode"),
    ],
)
def test_cache_misses_the_same_text_under_another_revision_or_input_mode_after_reading_the_manifest(
    cache_root, asked
):
    put_rows(cache_root, [HELLO_WORLD], [ROW_HELLO_WORLD])
    cache = FileEmbeddingCache(cache_root)
    cache.get([HELLO_WORLD])
    rows = cache.get([asked])
    assert as_lists(rows) == [None]


def test_embed_cached_on_one_cache_makes_no_model_call_for_texts_it_embedded_earlier(cache_root):
    cache = FileEmbeddingCache(cache_root)
    embed_cached(_TableEmbedder(FIRST_ROWS), cache, ["hello", "abc"], "document")
    again = _TableEmbedder(SECOND_ROWS)
    embed_cached(again, cache, ["hello", "abc"], "document")
    assert again.calls == []


def test_embed_cached_on_one_cache_returns_the_vectors_it_stored_earlier(cache_root):
    cache = FileEmbeddingCache(cache_root)
    embed_cached(_TableEmbedder(FIRST_ROWS), cache, ["hello", "abc"], "document")
    vectors = embed_cached(_TableEmbedder(SECOND_ROWS), cache, ["hello", "abc"], "document")
    assert np.asarray(vectors).tolist() == [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]


# A manifest that fails validation is refused.


@pytest.mark.parametrize(
    "version",
    [
        pytest.param("1.0.0", id="code-version"),
        pytest.param("1.1.0", id="minor-newer"),
        pytest.param("1.0.1", id="patch-newer"),
    ],
)
def test_cache_serves_a_hand_written_manifest_entry_at_a_version_of_the_same_major(cache_root, version):
    write_revision(cache_root, REVISION_A, [entry(SHA256_HELLO_WORLD, 0, schema_version=version)], [ROW_HELLO_WORLD])
    rows = FileEmbeddingCache(cache_root).get([HELLO_WORLD])
    assert as_lists(rows) == [ROW_HELLO_WORLD]


@pytest.mark.parametrize(
    "version",
    [
        pytest.param("2.0.0", id="major-newer"),
        pytest.param("0.9.0", id="a-0x-version"),
    ],
)
def test_cache_refuses_a_manifest_entry_at_another_major_or_a_0x_version_naming_both(
    cache_root, version, read_refusal_messages
):
    write_revision(cache_root, REVISION_A, [entry(SHA256_HELLO_WORLD, 0, schema_version=version)], [ROW_HELLO_WORLD])
    with pytest.raises(ValidationError) as refusal:
        FileEmbeddingCache(cache_root).get([HELLO_WORLD])
    messages = read_refusal_messages(refusal)
    assert (version in messages, "1.0.0" in messages) == (True, True)


@pytest.mark.parametrize(
    ("changes", "without", "field"),
    [
        pytest.param({"unexpected": "value"}, (), "unexpected", id="extra-field"),
        pytest.param({}, ("row",), "row", id="row-missing"),
        pytest.param({"row": None}, (), "row", id="row-null"),
        pytest.param({"row": "zero"}, (), "row", id="row-not-an-integer"),
        pytest.param({"input_mode": "Document"}, (), "input_mode", id="input-mode-wrong-case"),
        pytest.param({"input_mode": "passage"}, (), "input_mode", id="input-mode-unknown"),
    ],
)
def test_cache_refuses_a_manifest_entry_that_breaks_the_entry_contract(cache_root, changes, without, field):
    write_revision(
        cache_root, REVISION_A, [entry(SHA256_HELLO_WORLD, 0, without=without, **changes)], [ROW_HELLO_WORLD]
    )
    with pytest.raises(ValidationError) as refusal:
        FileEmbeddingCache(cache_root).get([HELLO_WORLD])
    assert field in {error["loc"][-1] for error in refusal.value.errors()}


def test_cache_refuses_a_manifest_whose_mismatched_entry_is_not_the_one_asked(cache_root, read_refusal_messages):
    write_revision(
        cache_root,
        REVISION_A,
        [entry(SHA256_HELLO_WORLD, 0), entry(SHA256_ABC, 1, schema_version="2.0.0")],
        [ROW_HELLO_WORLD, ROW_ABC],
    )
    with pytest.raises(ValidationError) as refusal:
        FileEmbeddingCache(cache_root).get([HELLO_WORLD])
    messages = read_refusal_messages(refusal)
    assert ("2.0.0" in messages, "1.0.0" in messages) == (True, True)


def test_cache_refuses_again_on_the_lookup_after_it_refused_a_manifest(cache_root, read_refusal_messages):
    write_revision(cache_root, REVISION_A, [entry(SHA256_HELLO_WORLD, 0, schema_version="2.0.0")], [ROW_HELLO_WORLD])
    cache = FileEmbeddingCache(cache_root)
    with pytest.raises(ValidationError):
        cache.get([HELLO_WORLD])
    with pytest.raises(ValidationError) as refusal:
        cache.get([HELLO_WORLD])
    messages = read_refusal_messages(refusal)
    assert ("2.0.0" in messages, "1.0.0" in messages) == (True, True)


def test_cache_refuses_a_second_revisions_mismatched_manifest_read_after_the_first(
    cache_root, read_refusal_messages
):
    write_revision(cache_root, REVISION_A, [entry(SHA256_HELLO_WORLD, 0)], [ROW_HELLO_WORLD])
    write_revision(
        cache_root,
        REVISION_B,
        [entry(SHA256_HELLO_WORLD, 0, revision=REVISION_B, schema_version="2.0.0")],
        [ROW_HELLO_WORLD_REVISION_B],
    )
    cache = FileEmbeddingCache(cache_root)
    cache.get([HELLO_WORLD])
    with pytest.raises(ValidationError) as refusal:
        cache.get([HELLO_WORLD_REVISION_B])
    messages = read_refusal_messages(refusal)
    assert ("2.0.0" in messages, "1.0.0" in messages) == (True, True)


# Another writer's manifest: replaced after the first read, or ending without a newline.


@pytest.mark.parametrize(
    ("replacement_lines", "replacement_rows", "later_ns"),
    [
        pytest.param(
            [
                entry(SHA256_HELLO, 0, shard=SHARD_REPLACED),
                entry(SHA256_ABC, 1, shard=SHARD_REPLACED),
                entry(SHA256_HELLO_WORLD, 2, shard=SHARD_REPLACED),
            ],
            [ROW_HELLO, ROW_ABC, ROW_HELLO_WORLD],
            0,
            id="larger",
        ),
        pytest.param(
            [entry(SHA256_HELLO, 0, shard=SHARD_REPLACED)],
            [ROW_HELLO],
            0,
            id="smaller",
        ),
        pytest.param(
            [entry(SHA256_HELLO, 0, shard=SHARD_REPLACED), entry(SHA256_ABC, 1, shard=SHARD_REPLACED)],
            [ROW_HELLO, ROW_ABC],
            ONE_SECOND_NS,
            id="same-size-written-later",
        ),
    ],
)
def test_cache_serves_a_manifest_another_writer_replaced_after_its_first_read(
    cache_root, replacement_lines, replacement_rows, later_ns
):
    write_revision(
        cache_root, REVISION_A, [entry(SHA256_HELLO_WORLD, 0), entry(SHA256_ABC, 1)], [ROW_HELLO_WORLD, ROW_ABC]
    )
    cache = FileEmbeddingCache(cache_root)
    cache.get([HELLO_WORLD])
    manifest = cache_root / TOY_MODEL / REVISION_A / MANIFEST
    before = manifest.stat()
    write_revision(cache_root, REVISION_A, replacement_lines, replacement_rows, shard=SHARD_REPLACED)
    os.utime(manifest, ns=(before.st_atime_ns, before.st_mtime_ns + later_ns))
    rows = cache.get([HELLO])
    assert as_lists(rows) == [ROW_HELLO]


def test_cache_refuses_a_mismatched_manifest_another_writer_put_in_place_after_its_first_read(
    cache_root, read_refusal_messages
):
    write_revision(cache_root, REVISION_A, [entry(SHA256_HELLO_WORLD, 0)], [ROW_HELLO_WORLD])
    cache = FileEmbeddingCache(cache_root)
    cache.get([HELLO_WORLD])
    manifest = cache_root / TOY_MODEL / REVISION_A / MANIFEST
    before = manifest.stat()
    write_revision(
        cache_root,
        REVISION_A,
        [entry(SHA256_HELLO_WORLD, 0, schema_version="2.0.0", shard=SHARD_REPLACED)],
        [ROW_HELLO_WORLD],
        shard=SHARD_REPLACED,
    )
    os.utime(manifest, ns=(before.st_atime_ns, before.st_mtime_ns + ONE_SECOND_NS))
    with pytest.raises(ValidationError) as refusal:
        cache.get([HELLO_WORLD])
    messages = read_refusal_messages(refusal)
    assert ("2.0.0" in messages, "1.0.0" in messages) == (True, True)


def test_cache_serves_a_manifest_entry_on_a_last_line_with_no_newline(cache_root):
    write_revision(
        cache_root,
        REVISION_A,
        [entry(SHA256_HELLO_WORLD, 0), entry(SHA256_ABC, 1)],
        [ROW_HELLO_WORLD, ROW_ABC],
        ending="",
    )
    rows = FileEmbeddingCache(cache_root).get([ABC])
    assert as_lists(rows) == [ROW_ABC]


def test_cache_refuses_a_mismatched_manifest_entry_on_a_last_line_with_no_newline(
    cache_root, read_refusal_messages
):
    write_revision(
        cache_root,
        REVISION_A,
        [entry(SHA256_HELLO_WORLD, 0), entry(SHA256_ABC, 1, schema_version="2.0.0")],
        [ROW_HELLO_WORLD, ROW_ABC],
        ending="",
    )
    with pytest.raises(ValidationError) as refusal:
        FileEmbeddingCache(cache_root).get([ABC])
    messages = read_refusal_messages(refusal)
    assert ("2.0.0" in messages, "1.0.0" in messages) == (True, True)
