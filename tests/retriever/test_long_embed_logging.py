"""A build that must embed more than 256 texts logs one WARNING with the count and the fact that later builds read the
vector cache, then one INFO line for each part of texts it embeds; a build that must embed 256 or fewer logs neither.

A build must embed the texts the vector cache lacks. Every build with the cache here is of one document with more than 512
view texts, and the cache is filled beforehand with all of them but the number a test leaves. The embedder is the external
boundary: one call of it is one part.

A build without the vector cache, whose embedder declares no model and revision, embeds every text in one call, which is
one part. Its WARNING says that no vector is kept, so every build embeds them again. Its documents are the same one with
the number of operations a test gives, three view texts each.
"""

import json
import logging
import re
from types import SimpleNamespace

import pytest
from matching_fixtures import RecordingEmbedder, fill

from jsonrag import OpenAPI30Retriever
from jsonrag.embedding_cache import FileEmbeddingCache, make_cache_key
from jsonrag.protocols import Embedder

SHELVES = json.dumps(
    fill({"openapi": "3.0.3", "info": {"title": "Shelves", "version": "1.0.0"}, "paths": {}}, operations=200)
)
# Each WARNING names the way to build without embedding, ranking="lexical", in either quote.
LEXICAL = re.compile(r"""ranking=["']lexical["']""")


@pytest.fixture(scope="module")
def view_texts(make_hash_embedder, tmp_path_factory):
    """Every distinct text a build of the document embeds when its cache is empty."""
    embedder = RecordingEmbedder(make_hash_embedder())
    OpenAPI30Retriever(SHELVES, embedder=embedder, cache_directory=tmp_path_factory.mktemp("every-text"))
    return sorted(set(embedder.list_texts("document")))


@pytest.fixture
def build_missing(view_texts, hash_embedder, caplog, tmp_path):
    """Build with a vector cache that lacks the number of texts given. Returns the sizes of the parts embedded and the
    records jsonrag logged at INFO or above, in the order logged."""

    def build(missing):
        cached = view_texts[missing:]
        keys = [make_cache_key(hash_embedder, "document", text) for text in cached]
        FileEmbeddingCache(tmp_path).put(keys, hash_embedder.embed(cached, "document"))
        embedder = RecordingEmbedder(hash_embedder)
        caplog.clear()
        with caplog.at_level(logging.INFO):
            OpenAPI30Retriever(SHELVES, embedder=embedder, cache_directory=tmp_path)
        records = [record for record in caplog.records if record.name.split(".")[0] == "jsonrag"]
        return SimpleNamespace(
            parts=[len(texts) for _mode, texts in embedder.calls],
            records=[record for record in records if record.levelno >= logging.INFO],
        )

    return build


@pytest.mark.parametrize(
    ("missing", "count"),
    [pytest.param(257, "257", id="one-over-a-part"), pytest.param(513, "513", id="one-over-two-parts")],
)
def test_build_that_embeds_more_than_256_texts_logs_one_warning_with_their_count(build_missing, missing, count):
    built = build_missing(missing)
    warnings = [record.getMessage() for record in built.records if record.levelno >= logging.WARNING]
    assert (sum(built.parts), len(warnings)) == (missing, 1)
    assert count in re.findall(r"\d+", warnings[0])


def test_warning_names_ranking_lexical_as_the_way_to_build_without_embedding(build_missing):
    built = build_missing(257)
    warnings = [record.getMessage() for record in built.records if record.levelno == logging.WARNING]
    assert [LEXICAL.search(message) is not None for message in warnings] == [True]


def test_warning_says_that_later_builds_read_the_vector_cache(build_missing):
    built = build_missing(257)
    warnings = [record.getMessage().lower() for record in built.records if record.levelno == logging.WARNING]
    assert [("later build" in message, "vector cache" in message) for message in warnings] == [(True, True)]


@pytest.mark.parametrize(
    ("missing", "fewest_parts"),
    [pytest.param(257, 2, id="one-over-a-part"), pytest.param(513, 3, id="one-over-two-parts")],
)
def test_warning_is_followed_by_one_info_line_for_each_part_embedded(build_missing, missing, fewest_parts):
    built = build_missing(missing)
    levels = [record.levelno for record in built.records]
    assert len(built.parts) >= fewest_parts
    assert levels == [logging.WARNING] + [logging.INFO] * len(built.parts)


@pytest.mark.parametrize(
    "missing", [pytest.param(256, id="a-whole-part"), pytest.param(0, id="every-text-in-the-vector-cache")]
)
def test_build_that_embeds_256_texts_or_fewer_logs_no_warning_or_info_line(build_missing, missing):
    built = build_missing(missing)
    assert (sum(built.parts), [record.getMessage() for record in built.records]) == (missing, [])


class UndeclaredEmbedder(RecordingEmbedder):
    """Declares no model and no revision: both are the protocol's own. Keeps what `list_records` returns as each embed call
    ends, so a test can tell a line logged before the call returned from one logged after it."""

    model = Embedder.model
    revision = Embedder.revision

    def __init__(self, embedder, list_records):
        super().__init__(embedder)
        self._list_records = list_records
        self.records_before_return = []

    def embed(self, texts, mode):
        vectors = super().embed(texts, mode)
        self.records_before_return.extend(self._list_records())
        return vectors


@pytest.fixture
def build_uncached(hash_embedder, caplog, tmp_path):
    """Build the document with the number of operations given, without the vector cache. Returns the sizes of the parts
    embedded, the records jsonrag logged at INFO or above, and those of them logged before the embedder's call returned."""

    def list_records():
        records = [record for record in caplog.records if record.name.split(".")[0] == "jsonrag"]
        return [record for record in records if record.levelno >= logging.INFO]

    def build(operations):
        document = json.dumps(fill({**json.loads(SHELVES), "paths": {}}, operations=operations))
        embedder = UndeclaredEmbedder(hash_embedder, list_records)
        caplog.clear()
        with caplog.at_level(logging.INFO):
            OpenAPI30Retriever(document, embedder=embedder, cache_directory=tmp_path)
        return SimpleNamespace(
            parts=[len(texts) for _mode, texts in embedder.calls],
            records=list_records(),
            records_before_return=embedder.records_before_return,
        )

    return build


@pytest.mark.parametrize(
    ("operations", "texts"),
    [pytest.param(86, 258, id="just-over-a-part"), pytest.param(200, 600, id="over-two-parts")],
)
def test_uncached_build_of_more_than_256_texts_logs_one_warning_with_their_count_and_one_info_line(
    build_uncached, operations, texts
):
    built = build_uncached(operations)
    assert built.parts == [texts]
    assert [record.levelno for record in built.records] == [logging.WARNING, logging.INFO]
    assert str(texts) in re.findall(r"\d+", built.records[0].getMessage())


def test_warning_of_an_uncached_build_says_that_no_vector_is_kept_and_every_build_embeds_again(build_uncached):
    built = build_uncached(86)
    warnings = [record.getMessage().lower() for record in built.records if record.levelno == logging.WARNING]
    facts = ("no vector", "every build", "again")
    assert [[fact in message for fact in facts] for message in warnings] == [[True, True, True]]


def test_warning_of_an_uncached_build_names_ranking_lexical_as_the_way_to_build_without_embedding(build_uncached):
    built = build_uncached(86)
    warnings = [record.getMessage() for record in built.records if record.levelno == logging.WARNING]
    assert [LEXICAL.search(message) is not None for message in warnings] == [True]


def test_info_line_of_an_uncached_build_is_logged_after_the_embedder_returns(build_uncached):
    built = build_uncached(86)
    before_return = [record.levelno for record in built.records_before_return]
    levels = [record.levelno for record in built.records]
    assert (before_return.count(logging.INFO), levels.count(logging.INFO)) == (0, 1)


def test_uncached_build_of_256_texts_or_fewer_logs_no_warning_or_info_line(build_uncached):
    # 85 operations of three view texts are the most that stay within 256.
    built = build_uncached(85)
    assert (built.parts, [record.getMessage() for record in built.records]) == ([255], [])
