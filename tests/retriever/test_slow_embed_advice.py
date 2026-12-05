"""The slow-embed warning, logged when a build would embed more texts than its threshold, names `ranking="lexical"` as
the way to build without embedding.

Two builds log it: one through the vector cache, whose cache is empty, and one whose embedder declares no model and
revision, so no vector is kept (test_long_embed_logging.py holds what else each warning says). The document has 200
operations of three view texts each, 600 texts, well over the threshold. The embedder is the external boundary.
"""

import json
import logging
import re

import pytest
from matching_fixtures import RecordingEmbedder, fill

from jsonrag import OpenAPI30Retriever
from jsonrag.protocols import Embedder

SHELVES = json.dumps(
    fill({"openapi": "3.0.3", "info": {"title": "Shelves", "version": "1.0.0"}, "paths": {}}, operations=200)
)
LEXICAL = re.compile(r"""ranking=["']lexical["']""")


class UndeclaredEmbedder(RecordingEmbedder):
    """Declares no model and no revision: both are the protocol's own, so the build keeps no vector."""

    model = Embedder.model
    revision = Embedder.revision


def as_given(embedder):
    return embedder


@pytest.mark.parametrize(
    "wrap",
    [
        pytest.param(as_given, id="through-the-vector-cache"),
        pytest.param(UndeclaredEmbedder, id="without-the-vector-cache"),
    ],
)
def test_slow_embed_warning_names_ranking_lexical(hash_embedder, caplog, tmp_path, wrap):
    with caplog.at_level(logging.INFO):
        OpenAPI30Retriever(SHELVES, embedder=wrap(hash_embedder), cache_directory=tmp_path)
    warnings = [
        record.getMessage()
        for record in caplog.records
        if record.name.split(".")[0] == "jsonrag" and record.levelno == logging.WARNING
    ]
    assert [LEXICAL.search(message) is not None for message in warnings] == [True]
