"""One vector cache object per directory for the sweep and every retriever it opens (jsonrag_eval.sweep_rungs.shared_cache):
a FileEmbeddingCache reads its whole manifest into memory, and one per retriever ran the attended run out of memory."""

from sweep_fixtures import CERTS, PATIENT, build_sweeper

from jsonrag.embedding_cache import FileEmbeddingCache
from jsonrag_eval import sweep_rungs


def test_the_sweeper_and_every_retriever_it_opens_share_one_cache_object(tmp_path, hash_embedder, monkeypatch):
    opened = []

    class Counted(FileEmbeddingCache):
        def __init__(self, root):
            opened.append(root)
            super().__init__(root)

    monkeypatch.setattr(sweep_rungs, "FileEmbeddingCache", Counted)
    monkeypatch.setattr(sweep_rungs, "_SHARED_CACHES", {})
    sweeper = build_sweeper(tmp_path, hash_embedder)
    sweeper.retriever(sweeper.documents([CERTS]), "hybrid")
    sweeper.retriever(sweeper.documents([PATIENT]), "embedding")
    assert len(opened) == 1


def test_shared_cache_gives_one_object_per_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(sweep_rungs, "_SHARED_CACHES", {})
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    first = sweep_rungs.shared_cache(tmp_path / "a")
    assert sweep_rungs.shared_cache(tmp_path / "a" / ".." / "a") is first
    assert sweep_rungs.shared_cache(tmp_path / "b") is not first
