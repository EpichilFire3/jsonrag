"""The local embedder and the file embedding cache pass the embedder and embedding cache conformance
suites PHC-01 ships (.spec/p1-harness-core.md, requirements 14 and 18; ticket criterion 7).

The cache suite opens the store through the factory it is given; every open here is the same
directory, so what one open puts another can read.
"""

from jsonrag.conformance import check_cache, check_embedder
from jsonrag.embedding_cache import FileEmbeddingCache

SAMPLE_TEXTS = ["list all pets", "cancel an authorised payment", "health check"]


def test_embedder_suite_passes_the_local_embedder(bge_small):
    assert check_embedder(bge_small, SAMPLE_TEXTS) is None


def test_cache_suite_passes_the_file_embedding_cache_reopened_on_one_directory(cache_root):
    assert check_cache(lambda: FileEmbeddingCache(cache_root)) is None
