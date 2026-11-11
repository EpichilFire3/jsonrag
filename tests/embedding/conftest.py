"""Fixtures shared by the embedding tests.

The local embedder runs bge-small-en-v1.5 on the CPU provider. It is built once per session, because
building its ONNX session is the expensive part and no test changes an embedder. The embedder with
test prefixes carries input prefixes chosen here, so every token count a test expects is hand-derived
from the prefix and the text and never from the product's own prefix choice
(.spec/p1-harness-core.md, requirement 17: "special tokens and any input prefix included").

The cache directory is an empty temporary directory per test, outside any git checkout.
"""

import pytest

from jsonrag.local_embedder import LocalEmbedder

BGE_SMALL_MODEL = "BAAI/bge-small-en-v1.5"
BGE_SMALL_PINNED_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"

# No document prefix. The query prefix is three tokens in the model's tokenizer: find, this, colon.
TEST_PREFIXES = {"document": "", "query": "find this: "}


@pytest.fixture(scope="session")
def bge_small():
    """bge-small-en-v1.5 at the embedder's default pinned revision and prefixes, on the CPU provider."""
    return LocalEmbedder(provider="cpu")


@pytest.fixture(scope="session")
def bge_small_with_test_prefixes():
    """bge-small-en-v1.5 at a named revision on the CPU provider, with no document prefix and a
    three-token query prefix."""
    return LocalEmbedder(
        BGE_SMALL_MODEL,
        BGE_SMALL_PINNED_REVISION,
        provider="cpu",
        prefixes=TEST_PREFIXES,
    )


@pytest.fixture
def cache_root(tmp_path):
    """An empty cache directory inside the test's temporary directory."""
    root = tmp_path / "embedding-cache"
    root.mkdir()
    return root
