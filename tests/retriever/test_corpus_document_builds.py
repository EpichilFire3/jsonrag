"""The real corpus builds, in the real-data tier (core-promotion spec, requirements 4, 5 and 44; ticket criterion 8).

Every W-GURU, W-BIG and W-SOC document builds with the class of the version it declares. The two W-REST specifications
have coercible errors. These tests run only with --realdata.
"""

import pytest

pytestmark = pytest.mark.realdata


def test_corpus_document_builds(corpus_root, corpus_document, build_corpus_document):
    retriever = build_corpus_document(corpus_document)
    # Every version requires info; 3.1 does not require paths.
    assert "info" in retriever.document


def test_spotify_builds_with_coercions(build_corpus_document, list_coercions):
    # The ticket says that there are coercions, not how many.
    assert len(list_coercions(build_corpus_document("w-rest/spotify_oas.json"))) >= 1


def test_tmdb_builds_with_one_omission_of_its_cache_key(build_corpus_document, list_coercions):
    coercions = list_coercions(build_corpus_document("w-rest/tmdb_oas.json"))
    assert [(pointer.rpartition("/")[2], coerced) for pointer, _original, coerced in coercions] == [
        ("cache", "omitted")
    ]
