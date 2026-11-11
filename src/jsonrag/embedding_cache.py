"""The embedding cache: numpy shards plus one JSONL manifest per model revision, the one format the
local embedder, the HTTP embedder and the GPU cache filler all write."""
import re
from collections.abc import Sequence
from hashlib import sha256
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from jsonrag.contracts import EmbeddingCacheEntry, InputMode
from jsonrag.protocols import CacheKey, Embedder, EmbeddingCache, Vectors

MANIFEST = "manifest.jsonl"


def key_for(embedder: Embedder, mode: InputMode, text: str) -> CacheKey:
    return CacheKey(embedder.model, embedder.revision, mode, sha256(text.encode()).hexdigest())


def _inside_checkout(path: Path) -> bool:
    return any((parent / ".git").exists() for parent in (path, *path.parents))


class FileEmbeddingCache(EmbeddingCache):
    """<root>/<model>/<revision>/ holds manifest.jsonl and shard-<n>.npy. Every put writes one new
    shard, so a shard is never rewritten and a reader never sees a half-written row."""

    def __init__(self, root: Path) -> None:
        root = root.resolve()
        if _inside_checkout(root):
            raise ValueError(f"the cache directory {root} is inside a git checkout; keep it outside version control")
        self._root = root

    def _revision_dir(self, key: CacheKey) -> Path:
        return self._root / re.sub(r"[^A-Za-z0-9._-]", "--", key.model) / key.revision

    def _entries(self, directory: Path) -> dict[tuple[InputMode, str], EmbeddingCacheEntry]:
        manifest = directory / MANIFEST
        if not manifest.exists():
            return {}
        parsed = (EmbeddingCacheEntry.model_validate_json(line) for line in manifest.read_text().splitlines())
        return {(entry.input_mode, entry.sha256): entry for entry in parsed}

    def get(self, keys: Sequence[CacheKey]) -> list[NDArray[np.float32] | None]:
        found: list[NDArray[np.float32] | None] = []
        indexes: dict[Path, dict[tuple[InputMode, str], EmbeddingCacheEntry]] = {}
        shards: dict[Path, NDArray[np.float32]] = {}
        for key in keys:
            directory = self._revision_dir(key)
            if directory not in indexes:
                indexes[directory] = self._entries(directory)
            entry = indexes[directory].get((key.input_mode, key.sha256))
            if entry is None or entry.model != key.model or entry.revision != key.revision:
                found.append(None)
                continue
            shard = directory / entry.shard
            if shard not in shards:
                shards[shard] = np.load(shard)
            found.append(shards[shard][entry.row].copy())
        return found

    def put(self, keys: Sequence[CacheKey], vectors: Vectors) -> None:
        by_directory: dict[Path, list[int]] = {}
        for position, key in enumerate(keys):
            by_directory.setdefault(self._revision_dir(key), []).append(position)
        for directory, positions in by_directory.items():
            directory.mkdir(parents=True, exist_ok=True)
            shard = f"shard-{len(list(directory.glob('shard-*.npy'))):06d}.npy"
            np.save(directory / shard, np.asarray(vectors, dtype=np.float32)[positions])
            lines = [
                EmbeddingCacheEntry(
                    model=keys[p].model, revision=keys[p].revision, input_mode=keys[p].input_mode,
                    sha256=keys[p].sha256, shard=shard, row=row,
                ).model_dump_json()
                for row, p in enumerate(positions)
            ]
            with open(directory / MANIFEST, "a") as manifest:
                manifest.write("\n".join(lines) + "\n")


def embed_cached(embedder: Embedder, cache: EmbeddingCache, texts: Sequence[str], mode: InputMode) -> Vectors:
    """Only the texts the cache lacks reach the model, each once."""
    keys = [key_for(embedder, mode, text) for text in texts]
    found = cache.get(keys)
    missing = {key: text for key, text, hit in zip(keys, texts, found, strict=True) if hit is None}
    if missing:
        cache.put(list(missing), embedder.embed(list(missing.values()), mode))
        found = cache.get(keys)
    return np.stack(found) if found else np.zeros((0, 0), dtype=np.float32)


def truncated(embedder: Embedder, texts: Sequence[str], mode: InputMode) -> list[bool]:
    """Which texts the model truncates, by their count in its own tokenizer."""
    return [count > embedder.input_limit for count in embedder.count_tokens(texts, mode)]
