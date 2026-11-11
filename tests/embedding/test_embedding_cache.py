"""The embedding cache is content-addressed by (model id, model revision, input mode, sha256 of the
exact input text). A text already embedded under a key comes back from the cache and no model call is
made; a text under another revision or input mode is a different key, a miss, and is embedded again
(.spec/p1-harness-core.md, requirements 18 and 45).

Keys are built by hand from requirement 18's definition, with the published sha256 digests of the
texts' UTF-8 bytes. The model behind embed_cached here is mostly an experiment-variant embedder,
written outside the product package the way the PHC-01 conformance tests write theirs: it returns
literal float32 rows from a table, so a vector from the cache is told apart from one the model made,
and it records each text that reaches it, because requirement 18 states "no model call is made" as
behaviour. A text outside its table is an error. The local embedder's own path through the cache is
the first embed_cached test, proven by value: the model cannot produce a three-wide vector.
"""

import numpy as np
import pytest

from jsonrag.embedding_cache import FileEmbeddingCache, embed_cached, make_cache_key
from jsonrag.protocols import CacheKey, Embedder

BGE_SMALL_MODEL = "BAAI/bge-small-en-v1.5"
BGE_SMALL_PINNED_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"

TOY_MODEL = "toy/table-embedder"
REVISION_A = "1111111111111111111111111111111111111111"
REVISION_B = "2222222222222222222222222222222222222222"

SHA256_EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
SHA256_HELLO = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
SHA256_HELLO_WORLD = "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"
SHA256_HELLO_WORLD_NEWLINE = "a948904f2f0f479b8f8197694b30184b0d2ed1c1cd2a1ec0fb85d299a192a447"
SHA256_HELLO_WORLD_TITLE_CASE = "a591a6d40bf420404a011733cfb7b190d62c65bf0bcda32b57b277d9ad9f146e"

# One literal row per (revision, input mode, text). Every value is exact in float32.
TABLE = {
    (REVISION_A, "document", "hello"): [1.0, 0.0, 0.0],
    (REVISION_A, "document", "hello world"): [0.0, 1.0, 0.0],
    (REVISION_A, "document", "abc"): [0.0, 0.0, 1.0],
    (REVISION_A, "query", "hello"): [0.5, 0.5, 0.0],
    (REVISION_A, "query", "hello world"): [0.0, 0.5, 0.5],
    (REVISION_B, "document", "hello"): [0.25, 0.75, 0.0],
    (REVISION_B, "document", "hello world"): [0.0, 0.25, 0.75],
}

PINNED_HELLO_WORLD_DOCUMENT = CacheKey(
    model=BGE_SMALL_MODEL,
    revision=BGE_SMALL_PINNED_REVISION,
    input_mode="document",
    sha256=SHA256_HELLO_WORLD,
)
ROW = [0.5, 0.25, 0.125]


class _TableEmbedder(Embedder):
    """An experiment-variant embedder at one revision: the table's row for each (revision, mode,
    text), and a record of every call's texts. aembed is the contract's default."""

    def __init__(self, revision: str) -> None:
        self._revision = revision
        self.calls: list[list[str]] = []

    @property
    def model(self) -> str:
        return TOY_MODEL

    @property
    def revision(self) -> str:
        return self._revision

    @property
    def input_limit(self) -> int:
        return 512

    def count_tokens(self, texts, mode):
        return [len(text.split()) + 2 for text in texts]

    def embed(self, texts, mode):
        self.calls.append(list(texts))
        rows = [TABLE[(self._revision, mode, text)] for text in texts]
        return np.array(rows, dtype=np.float32).reshape(len(rows), 3)

    @property
    def texts_embedded(self) -> list[str]:
        return [text for call in self.calls for text in call]


def toy_key(revision: str, mode: str, sha256: str) -> CacheKey:
    return CacheKey(model=TOY_MODEL, revision=revision, input_mode=mode, sha256=sha256)


def as_lists(rows) -> list:
    """Each row the cache returned as a list of floats; a miss stays None."""
    return [np.asarray(row).tolist() for row in rows]


def put_rows(root, keys, rows) -> None:
    FileEmbeddingCache(root).put(keys, np.array(rows, dtype=np.float32))


# The cache itself.


def test_cache_returns_the_vector_put_under_a_key_from_a_fresh_open_of_its_directory(cache_root):
    put_rows(cache_root, [PINNED_HELLO_WORLD_DOCUMENT], [ROW])
    rows = FileEmbeddingCache(cache_root).get([PINNED_HELLO_WORLD_DOCUMENT])
    assert as_lists(rows) == [ROW]


def test_cache_misses_every_key_in_an_empty_directory(cache_root):
    rows = FileEmbeddingCache(cache_root).get([PINNED_HELLO_WORLD_DOCUMENT])
    assert as_lists(rows) == [None]


@pytest.mark.parametrize(
    "asked",
    [
        pytest.param(
            CacheKey(
                model="BAAI/bge-base-en-v1.5",
                revision=BGE_SMALL_PINNED_REVISION,
                input_mode="document",
                sha256=SHA256_HELLO_WORLD,
            ),
            id="other-model",
        ),
        pytest.param(
            CacheKey(
                model=BGE_SMALL_MODEL,
                revision=REVISION_B,
                input_mode="document",
                sha256=SHA256_HELLO_WORLD,
            ),
            id="other-revision",
        ),
        pytest.param(
            CacheKey(
                model=BGE_SMALL_MODEL,
                revision=BGE_SMALL_PINNED_REVISION,
                input_mode="query",
                sha256=SHA256_HELLO_WORLD,
            ),
            id="other-input-mode",
        ),
        pytest.param(
            CacheKey(
                model=BGE_SMALL_MODEL,
                revision=BGE_SMALL_PINNED_REVISION,
                input_mode="document",
                sha256=SHA256_HELLO_WORLD_NEWLINE,
            ),
            id="other-text-digest",
        ),
    ],
)
def test_cache_misses_a_key_that_differs_from_the_put_key_in_one_part(cache_root, asked):
    cache = FileEmbeddingCache(cache_root)
    cache.put([PINNED_HELLO_WORLD_DOCUMENT], np.array([ROW], dtype=np.float32))
    assert as_lists(cache.get([asked])) == [None]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        pytest.param(
            toy_key(REVISION_A, "document", SHA256_HELLO_WORLD),
            toy_key(REVISION_B, "document", SHA256_HELLO_WORLD),
            id="revisions",
        ),
        pytest.param(
            toy_key(REVISION_A, "document", SHA256_HELLO_WORLD),
            toy_key(REVISION_A, "query", SHA256_HELLO_WORLD),
            id="input-modes",
        ),
    ],
)
def test_cache_keeps_a_separate_vector_for_each_revision_or_input_mode_of_the_same_text(cache_root, first, second):
    cache = FileEmbeddingCache(cache_root)
    cache.put([first], np.array([[1.0, 0.0, 0.0]], dtype=np.float32))
    cache.put([second], np.array([[0.0, 1.0, 0.0]], dtype=np.float32))
    assert as_lists(cache.get([first, second])) == [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]


def test_cache_returns_vectors_in_the_order_the_keys_are_asked(cache_root):
    hello = toy_key(REVISION_A, "document", SHA256_HELLO)
    hello_world = toy_key(REVISION_A, "document", SHA256_HELLO_WORLD)
    abc = toy_key(REVISION_A, "document", SHA256_ABC)
    put_rows(cache_root, [hello, hello_world, abc], [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    rows = FileEmbeddingCache(cache_root).get([abc, hello])
    assert as_lists(rows) == [[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]]


# The cache key.


@pytest.mark.parametrize(
    ("mode", "text", "sha256"),
    [
        pytest.param("document", "", SHA256_EMPTY, id="empty-text"),
        pytest.param("document", "hello world", SHA256_HELLO_WORLD, id="document-mode"),
        pytest.param("query", "hello world", SHA256_HELLO_WORLD, id="query-mode"),
        pytest.param("document", "hello world\n", SHA256_HELLO_WORLD_NEWLINE, id="trailing-newline-kept"),
        pytest.param("document", "Hello World", SHA256_HELLO_WORLD_TITLE_CASE, id="case-kept"),
    ],
)
def test_cache_key_is_the_model_revision_input_mode_and_sha256_of_the_exact_text(mode, text, sha256):
    key = make_cache_key(_TableEmbedder(REVISION_A), mode, text)
    assert key == CacheKey(model=TOY_MODEL, revision=REVISION_A, input_mode=mode, sha256=sha256)


def test_cache_key_tells_apart_the_two_normal_forms_of_an_accented_text():
    embedder = _TableEmbedder(REVISION_A)
    composed = make_cache_key(embedder, "document", "café")
    decomposed = make_cache_key(embedder, "document", "café")
    assert composed.sha256 != decomposed.sha256


# Embedding through the cache.


def test_embed_cached_returns_the_cached_vector_for_a_text_the_local_embedder_already_embedded(
    bge_small_at_pinned_revision, cache_root
):
    cache = FileEmbeddingCache(cache_root)
    cache.put([PINNED_HELLO_WORLD_DOCUMENT], np.array([ROW], dtype=np.float32))
    vectors = embed_cached(bge_small_at_pinned_revision, cache, ["hello world"], "document")
    assert np.asarray(vectors).tolist() == [ROW]


def test_embed_cached_makes_no_model_call_for_texts_already_embedded_under_the_same_key(cache_root):
    embed_cached(_TableEmbedder(REVISION_A), FileEmbeddingCache(cache_root), ["hello", "hello world"], "document")
    again = _TableEmbedder(REVISION_A)
    embed_cached(again, FileEmbeddingCache(cache_root), ["hello", "hello world"], "document")
    assert again.calls == []


def test_embed_cached_sends_only_the_texts_the_cache_lacks_to_the_model(cache_root):
    put_rows(
        cache_root,
        [toy_key(REVISION_A, "document", SHA256_HELLO), toy_key(REVISION_A, "document", SHA256_HELLO_WORLD)],
        [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
    )
    embedder = _TableEmbedder(REVISION_A)
    embed_cached(embedder, FileEmbeddingCache(cache_root), ["hello", "abc", "hello world"], "document")
    assert embedder.texts_embedded == ["abc"]


def test_embed_cached_returns_cached_and_new_vectors_in_the_order_of_the_texts(cache_root):
    # The cached rows differ from the table's, so each row's origin shows.
    put_rows(
        cache_root,
        [toy_key(REVISION_A, "document", SHA256_HELLO), toy_key(REVISION_A, "document", SHA256_HELLO_WORLD)],
        [[-1.0, 0.0, 0.0], [0.0, -1.0, 0.0]],
    )
    vectors = embed_cached(
        _TableEmbedder(REVISION_A), FileEmbeddingCache(cache_root), ["hello", "abc", "hello world"], "document"
    )
    assert np.asarray(vectors).tolist() == [[-1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]]


def test_embed_cached_returns_one_vector_for_each_occurrence_of_a_repeated_text(cache_root):
    vectors = embed_cached(_TableEmbedder(REVISION_A), FileEmbeddingCache(cache_root), ["hello", "hello"], "document")
    assert np.asarray(vectors).tolist() == [[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]]


def test_embed_cached_stores_a_newly_embedded_text_under_its_content_address(cache_root):
    embed_cached(_TableEmbedder(REVISION_A), FileEmbeddingCache(cache_root), ["abc"], "document")
    rows = FileEmbeddingCache(cache_root).get([toy_key(REVISION_A, "document", SHA256_ABC)])
    assert as_lists(rows) == [[0.0, 0.0, 1.0]]


@pytest.mark.parametrize(
    ("revision", "mode"),
    [
        pytest.param(REVISION_B, "document", id="other-revision"),
        pytest.param(REVISION_A, "query", id="other-input-mode"),
    ],
)
def test_embed_cached_embeds_again_a_text_requested_under_another_revision_or_input_mode(cache_root, revision, mode):
    put_rows(
        cache_root,
        [toy_key(REVISION_A, "document", SHA256_HELLO), toy_key(REVISION_A, "document", SHA256_HELLO_WORLD)],
        [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
    )
    embedder = _TableEmbedder(revision)
    embed_cached(embedder, FileEmbeddingCache(cache_root), ["hello", "hello world"], mode)
    assert sorted(embedder.texts_embedded) == ["hello", "hello world"]


@pytest.mark.parametrize(
    ("revision", "mode", "expected"),
    [
        pytest.param(REVISION_B, "document", [[0.25, 0.75, 0.0], [0.0, 0.25, 0.75]], id="other-revision"),
        pytest.param(REVISION_A, "query", [[0.5, 0.5, 0.0], [0.0, 0.5, 0.5]], id="other-input-mode"),
    ],
)
def test_embed_cached_never_returns_a_vector_cached_under_another_revision_or_input_mode(
    cache_root, revision, mode, expected
):
    put_rows(
        cache_root,
        [toy_key(REVISION_A, "document", SHA256_HELLO), toy_key(REVISION_A, "document", SHA256_HELLO_WORLD)],
        [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
    )
    vectors = embed_cached(_TableEmbedder(revision), FileEmbeddingCache(cache_root), ["hello", "hello world"], mode)
    assert np.asarray(vectors).tolist() == expected
