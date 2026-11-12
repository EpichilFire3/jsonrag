"""Fixtures shared by the embedding tests.

The local embedder runs bge-small-en-v1.5 on the CPU provider. It is built once per session, because
building its ONNX session is the expensive part and no test changes an embedder. Neither input mode
adds a prefix, so a token count is the text's own count in the model's tokenizer plus its special
tokens (.spec/p1-harness-core.md, requirement 17).

The cache directory is an empty temporary directory per test, outside any git checkout.
"""

import pytest

from jsonrag.local_embedder import LocalEmbedder

BGE_SMALL_MODEL = "BAAI/bge-small-en-v1.5"
BGE_SMALL_PINNED_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"


@pytest.fixture(scope="session")
def bge_small():
    """bge-small-en-v1.5 at the embedder's default pinned revision, on the CPU provider."""
    return LocalEmbedder(provider="cpu")


@pytest.fixture(scope="session")
def bge_small_at_pinned_revision():
    """bge-small-en-v1.5 at a named commit revision, on the CPU provider."""
    return LocalEmbedder(BGE_SMALL_MODEL, BGE_SMALL_PINNED_REVISION, provider="cpu")


@pytest.fixture
def cache_root(tmp_path):
    """An empty cache directory inside the test's temporary directory."""
    root = tmp_path / "embedding-cache"
    root.mkdir()
    return root
