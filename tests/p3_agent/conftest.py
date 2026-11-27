"""The fixture indexes the P3 agent tests read: each hand document of agent_fixtures.py built once per module through
the real adapter and OperationIndex, over the hash embedder and an embedding cache in its own temporary directory.
An index is only read by the tests, never changed."""

import pytest
from agent_fixtures import (
    ARCHIVE,
    ARCHIVE_NAME,
    ARCHIVE_SHA,
    KENNELS,
    KENNELS_NAME,
    KENNELS_SHA,
    ROOMS,
    ROOMS_NAME,
    ROOMS_SHA,
    build_index,
)


@pytest.fixture(scope="module")
def kennels_index(tmp_path_factory, make_hash_embedder):
    """The kennels document's index: three operations and the Kennel component."""
    return build_index(KENNELS, KENNELS_NAME, KENNELS_SHA, tmp_path_factory.mktemp("cache"), make_hash_embedder())


@pytest.fixture(scope="module")
def rooms_index(tmp_path_factory, make_hash_embedder):
    """The rooms document's index: eleven operations that all match "grooming room"."""
    return build_index(ROOMS, ROOMS_NAME, ROOMS_SHA, tmp_path_factory.mktemp("cache"), make_hash_embedder())


@pytest.fixture(scope="module")
def archive_index(tmp_path_factory, make_hash_embedder):
    """The kennels document with a 30,000-token unreferenced component: a specification over 30,000 tokens."""
    return build_index(ARCHIVE, ARCHIVE_NAME, ARCHIVE_SHA, tmp_path_factory.mktemp("cache"), make_hash_embedder())
