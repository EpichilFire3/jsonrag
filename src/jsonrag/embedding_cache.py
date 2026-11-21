"""The embedding cache: numpy shards plus one JSONL manifest per model revision, the one format the
local embedder, the HTTP embedder and the GPU cache filler all write."""
import re
import subprocess
import uuid
from collections.abc import Sequence
from hashlib import sha256
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from jsonrag.contracts import EmbeddingCacheEntry, InputMode
from jsonrag.protocols import CacheKey, Embedder, EmbeddingCache, Vectors

MANIFEST = "manifest.jsonl"


def make_cache_key(embedder: Embedder, mode: InputMode, text: str) -> CacheKey:
    return CacheKey(embedder.model, embedder.revision, mode, sha256(text.encode()).hexdigest())


def _is_untracked_location(path: Path) -> bool:
    """True outside any git checkout, or inside one whose ignore rules cover the path. The probe is a
    child because a directory-only pattern such as `.cache/` matches children, not a missing dir."""
    existing = next(parent for parent in (path, *path.parents) if parent.exists())

    def run_git(*args: str) -> int:
        return subprocess.run(["git", "-C", str(existing), *args], capture_output=True, timeout=30, check=False).returncode

    try:
        return run_git("rev-parse", "--is-inside-work-tree") != 0 or run_git("check-ignore", "-q", str(path / MANIFEST)) == 0
    except FileNotFoundError:
        # No git executable means no checkout that could track the root.
        return True


def _sanitise_name(part: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "-", part)


class FileEmbeddingCache(EmbeddingCache):
    """<root>/<model>/<revision>/ holds manifest.jsonl and shard-<id>.npy. Every put writes one new
    shard under a random name, so a shard is never rewritten, no other write can take its name, and
    a reader never sees a half-written row."""

    def __init__(self, root: Path) -> None:
        root = root.resolve()
        if not _is_untracked_location(root):
            raise ValueError(f"the cache directory {root} is inside a git checkout and not ignored by it")
        self._root = root
        self._indexes: dict[Path, tuple[int, dict[tuple[InputMode, str], EmbeddingCacheEntry]]] = {}

    def _locate_revision_dir(self, key: CacheKey) -> Path:
        return self._root / _sanitise_name(key.model) / _sanitise_name(key.revision)

    def _read_entries(self, directory: Path) -> dict[tuple[InputMode, str], EmbeddingCacheEntry]:
        """The directory's entries, parsed once per instance. The manifest is append-only, so a later
        call parses only the bytes past the last complete line already read, which also picks up what
        `put` or another writer appended since."""
        manifest = directory / MANIFEST
        if not manifest.exists():
            self._indexes.pop(directory, None)
            return {}
        size = manifest.stat().st_size
        offset, entries = self._indexes.get(directory, (0, {}))
        if size < offset:
            offset, entries = 0, {}
        if size > offset:
            with open(manifest, "rb") as handle:
                handle.seek(offset)
                tail = handle.read(size - offset)
            complete = tail[: tail.rfind(b"\n") + 1]
            fresh = dict(entries)
            for line in complete.decode().splitlines():
                entry = EmbeddingCacheEntry.model_validate_json(line)
                fresh[(entry.input_mode, entry.sha256)] = entry
            entries, offset = fresh, offset + len(complete)
            self._indexes[directory] = (offset, entries)
        return entries

    def get(self, keys: Sequence[CacheKey]) -> list[NDArray[np.float32] | None]:
        found: list[NDArray[np.float32] | None] = []
        indexes: dict[Path, dict[tuple[InputMode, str], EmbeddingCacheEntry]] = {}
        shards: dict[Path, NDArray[np.float32]] = {}
        for key in keys:
            directory = self._locate_revision_dir(key)
            if directory not in indexes:
                indexes[directory] = self._read_entries(directory)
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
            by_directory.setdefault(self._locate_revision_dir(key), []).append(position)
        for directory, positions in by_directory.items():
            directory.mkdir(parents=True, exist_ok=True)
            shard = f"shard-{uuid.uuid4().hex}.npy"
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
    keys = [make_cache_key(embedder, mode, text) for text in texts]
    found = cache.get(keys)
    missing = {key: text for key, text, hit in zip(keys, texts, found, strict=True) if hit is None}
    if missing:
        cache.put(list(missing), embedder.embed(list(missing.values()), mode))
        found = cache.get(keys)
    return np.stack(found) if found else np.zeros((0, 0), dtype=np.float32)


def flag_truncated(embedder: Embedder, texts: Sequence[str], mode: InputMode) -> list[bool]:
    """Which texts the model truncates, by their count in its own tokenizer."""
    return [count > embedder.input_limit for count in embedder.count_tokens(texts, mode)]
