"""A build embeds its view texts in parts of at most 256 and writes each part to the vector cache before the next, so a build
that is stopped loses one part (core-promotion spec, requirement 79).

The embedder is the external boundary. One that raises part way through stands for a build that was stopped. 200 operations
have three view texts each, which is at least three parts.
"""

import json
from itertools import pairwise

import numpy as np
import pytest
from matching_fixtures import RecordingEmbedder, fill, hello

from jsonrag import OpenAPI30Retriever
from jsonrag.embedding_cache import FileEmbeddingCache, embed_cached

SHELVES = json.dumps(
    fill({"openapi": "3.0.3", "info": {"title": "Shelves", "version": "1.0.0"}, "paths": {}}, operations=200)
)
# Every length from 1 to 600 words once, out of order: 7 and 600 have no common factor.
MIXED_LENGTHS = [hello(1 + number * 7 % 600) for number in range(600)]


class BuildStopped(Exception):
    """What the stopping embedder raises."""


class StoppingEmbedder(RecordingEmbedder):
    """Embeds two calls and raises on the third."""

    def embed(self, texts, mode):
        if len(self.calls) == 2:
            raise BuildStopped("stopped part way")
        return super().embed(texts, mode)


@pytest.fixture(scope="module")
def whole_build(make_hash_embedder, tmp_path_factory):
    """The embedder of a build that started with an empty cache and was not stopped."""
    embedder = RecordingEmbedder(make_hash_embedder())
    OpenAPI30Retriever(SHELVES, embedder=embedder, cache_directory=tmp_path_factory.mktemp("whole-build"))
    return embedder


def test_build_embeds_at_most_256_texts_at_a_time(whole_build):
    sizes = [len(texts) for _mode, texts in whole_build.calls]
    assert (sum(sizes) > 512, max(sizes) <= 256) == (True, True)


def test_build_started_again_embeds_only_the_texts_not_written(whole_build, hash_embedder, tmp_path):
    stopped, again = StoppingEmbedder(hash_embedder), RecordingEmbedder(hash_embedder)
    with pytest.raises(BuildStopped, match="stopped part way"):
        OpenAPI30Retriever(SHELVES, embedder=stopped, cache_directory=tmp_path)
    OpenAPI30Retriever(SHELVES, embedder=again, cache_directory=tmp_path)
    written = set(stopped.list_texts("document"))
    assert len(written) > 0
    assert sorted(again.list_texts("document")) == sorted(set(whole_build.list_texts("document")) - written)


def test_texts_of_similar_length_share_a_part(hash_embedder, tmp_path):
    embedder = RecordingEmbedder(hash_embedder)
    embed_cached(embedder, FileEmbeddingCache(tmp_path), MIXED_LENGTHS, "document")
    ranges = sorted((min(map(len, texts)), max(map(len, texts))) for _mode, texts in embedder.calls)
    assert len(ranges) >= 3
    assert [(left, right) for left, right in pairwise(ranges) if left[1] >= right[0]] == []


def test_each_text_keeps_its_own_vector_across_parts(hash_embedder, tmp_path):
    vectors = embed_cached(hash_embedder, FileEmbeddingCache(tmp_path), MIXED_LENGTHS, "document")
    np.testing.assert_allclose(vectors, hash_embedder.embed(MIXED_LENGTHS, "document"), rtol=0, atol=1e-6)
