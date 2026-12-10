"""A query's vector is read from the vector cache but never written to it, and the last 256 distinct queries are kept in
memory.

What reaches the embedder is read from a recording embedder, the external boundary.
"""

import json

import pytest
from matching_fixtures import RecordingEmbedder, read

from jsonrag import OpenAPI30Retriever
from jsonrag.embedding_cache import FileEmbeddingCache, embed_cached

PETS = json.dumps(
    {
        "openapi": "3.0.3",
        "info": {"title": "Pets", "version": "1.0.0"},
        "paths": {"/pets": read("listPets", "List every pet"), "/owners": read("listOwners", "List every owner")},
    }
)


def read_files(directory):
    """The content of every file under a directory, by path."""
    return {path.relative_to(directory): path.read_bytes() for path in directory.rglob("*") if path.is_file()}


def test_queries_add_nothing_to_the_vector_cache(hash_embedder, tmp_path):
    retriever = OpenAPI30Retriever(PETS, embedder=hash_embedder, cache_directory=tmp_path)
    built = read_files(tmp_path)
    for query in ("find my pet", "find its owner", "count the pets"):
        retriever.retrieve(query)
    assert (len(built) > 0, read_files(tmp_path) == built) == (True, True)


def test_query_in_the_vector_cache_does_not_reach_the_embedder(hash_embedder, tmp_path):
    embed_cached(hash_embedder, FileEmbeddingCache(tmp_path), ["find my pet"], "query")
    embedder = RecordingEmbedder(hash_embedder)
    # With the whole document off the query is ranked (spec Behaviour 3); otherwise PETS comes back whole.
    retriever = OpenAPI30Retriever(
        PETS,
        embedder=embedder,
        cache_directory=tmp_path,
        whole_document=False,
        rest_unit=False,
        result_cap=10,
    )
    context = retriever.retrieve("find my pet")
    assert context.results != ()
    assert embedder.list_texts("query") == []


@pytest.mark.parametrize(
    ("distinct", "embedded"),
    [
        pytest.param(256, 256, id="256-distinct-queries-the-first-is-kept"),
        pytest.param(257, 258, id="257-distinct-queries-the-first-is-dropped"),
    ],
)
def test_query_repeated_among_the_last_256_is_embedded_once(hash_embedder, tmp_path, distinct, embedded):
    embedder = RecordingEmbedder(hash_embedder)
    # With the whole document off every query is ranked (spec Behaviour 3); otherwise PETS comes back whole.
    retriever = OpenAPI30Retriever(
        PETS,
        embedder=embedder,
        cache_directory=tmp_path,
        whole_document=False,
        rest_unit=False,
        result_cap=10,
    )
    for number in [*range(distinct), 0]:
        retriever.retrieve(f"find pet {number}")
    assert len(embedder.list_texts("query")) == embedded
