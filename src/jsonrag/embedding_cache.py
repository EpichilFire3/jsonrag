"""The embedding cache: numpy shards plus one JSONL manifest per model revision, the one format the
local embedder, the HTTP embedder and the GPU cache filler all write."""

import logging
import re
import subprocess
import threading
import uuid
from collections.abc import Sequence
from hashlib import sha256
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from jsonrag.contracts import EmbeddingCacheEntry, InputMode
from jsonrag.protocols import CacheKey, Embedder, EmbeddingCache, Vectors

logger = logging.getLogger(__name__)

MANIFEST = "manifest.jsonl"
SLOW_EMBED_HINT = 'ranking="lexical" builds without embedding'
PART = 256  # texts embedded, then put, together: each put is a shard file, and a build stopped part way keeps its parts


def make_cache_key(embedder: Embedder, mode: InputMode, text: str) -> CacheKey:
    return CacheKey(embedder.model, embedder.revision, mode, sha256(text.encode()).hexdigest())


def _is_untracked_location(path: Path) -> bool:
    """True outside any git checkout, or inside one whose ignore rules cover the path. The probe is a
    child because a directory-only pattern such as `.cache/` matches children, not a missing dir."""
    existing = next(parent for parent in (path, *path.parents) if parent.exists())

    def run_git(*args: str) -> int:
        return subprocess.run(
            ["git", "-C", str(existing), *args], capture_output=True, timeout=30, check=False
        ).returncode

    try:
        return (
            run_git("rev-parse", "--is-inside-work-tree") != 0
            or run_git("check-ignore", "-q", str(path / MANIFEST)) == 0
        )
    except FileNotFoundError:
        # No git executable means no checkout that could track the root.
        return True


def _sanitise_name(part: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "-", part)


class FileEmbeddingCache(EmbeddingCache):
    """<root>/<model>/<revision>/ holds manifest.jsonl and shard-<id>.npy. Every put writes one new
    shard under a random name, so a shard is never rewritten, no other write can take its name, and
    a reader never sees a half-written row. One instance may be shared by threads: its index and the appends of its
    own puts are serialised by one lock, because `_read_entries` rewrites the index in place and a read of the
    manifest between the halves of a put's append would parse a torn last line."""

    def __init__(self, root: Path) -> None:
        root = root.resolve()
        if not _is_untracked_location(root):
            raise ValueError(f"the cache directory {root} is inside a git checkout and not ignored by it")
        self._root = root
        self._lock = threading.Lock()
        # Per directory: bytes consumed (complete lines only), the entries parsed from them, the last
        # bytes consumed, and the file's (inode, size, mtime) when read. An unchanged stat means nothing
        # was written; otherwise the last bytes show whether the file is still the one that was read.
        self._indexes: dict[
            Path, tuple[int, dict[tuple[InputMode, str], EmbeddingCacheEntry], bytes, tuple[int, int, int]]
        ] = {}

    def _locate_revision_dir(self, key: CacheKey) -> Path:
        return self._root / _sanitise_name(key.model) / _sanitise_name(key.revision)

    def _read_entries(self, directory: Path) -> dict[tuple[InputMode, str], EmbeddingCacheEntry]:
        """The directory's entries, parsed once per instance. Complete lines already read are kept and a
        later call parses only the bytes past them, which picks up what `put` or another writer appended.
        A manifest replaced by another writer no longer ends in the bytes last read, and is read afresh.
        A last line with no newline is parsed (and refused when invalid) on every call but not kept."""
        manifest = directory / MANIFEST
        if not manifest.exists():
            self._indexes.pop(directory, None)
            return {}
        stat = manifest.stat()
        identity = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
        offset, entries, anchor, seen = self._indexes.get(directory, (0, {}, b"", (0, 0, 0)))
        if offset and identity == seen and offset == stat.st_size:
            return entries
        with open(manifest, "rb") as handle:
            if offset and (stat.st_ino != seen[0] or stat.st_size < offset):
                offset, entries, anchor = 0, {}, b""
            elif offset:
                handle.seek(max(0, offset - len(anchor)))
                if handle.read(len(anchor)) != anchor:
                    offset, entries, anchor = 0, {}, b""
            handle.seek(offset)
            tail = handle.read()
        if not tail:
            self._indexes[directory] = (offset, entries, anchor, identity)
            return entries
        complete_length = tail.rfind(b"\n") + 1
        lines = tail.decode().splitlines()
        partial = complete_length < len(tail)
        kept = len(lines) - partial
        served = entries
        for number, line in enumerate(lines):
            entry = EmbeddingCacheEntry.model_validate_json(line)
            if number == kept:
                served = dict(entries)  # the unterminated last line is served, never kept
            served[(entry.input_mode, entry.sha256)] = entry
        if complete_length:
            offset += complete_length
            anchor = tail[max(0, complete_length - 64) : complete_length]
            self._indexes[directory] = (offset, entries, anchor, identity)
        elif offset == 0:
            self._indexes.pop(directory, None)
        return served

    def get(self, keys: Sequence[CacheKey]) -> list[NDArray[np.float32] | None]:
        with self._lock:
            return self._get(keys)

    def _get(self, keys: Sequence[CacheKey]) -> list[NDArray[np.float32] | None]:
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
                    model=keys[p].model,
                    revision=keys[p].revision,
                    input_mode=keys[p].input_mode,
                    sha256=keys[p].sha256,
                    shard=shard,
                    row=row,
                ).model_dump_json()
                for row, p in enumerate(positions)
            ]
            path = directory / MANIFEST
            with self._lock, open(path, "a+b") as manifest:
                manifest.seek(0, 2)
                unterminated = manifest.tell() > 0 and (manifest.seek(-1, 2), manifest.read(1))[1] != b"\n"
                manifest.write((b"\n" if unterminated else b"") + ("\n".join(lines) + "\n").encode())


def embed_cached(embedder: Embedder, cache: EmbeddingCache, texts: Sequence[str], mode: InputMode) -> Vectors:
    """Only the texts the cache lacks reach the model, each once, in parts of at most PART texts that are put before the
    next begins. The parts are cut from the texts by length, so that a model padding a batch to its longest text meets
    texts of one size."""
    keys = [make_cache_key(embedder, mode, text) for text in texts]
    found = cache.get(keys)
    missing = {key: text for key, text, hit in zip(keys, texts, found, strict=True) if hit is None}
    if missing:
        ordered = sorted(missing, key=lambda key: len(missing[key]))
        is_long = len(ordered) > PART
        if is_long:  # a WARNING, because the default logging shows nothing below it and a long embed looks like a hang
            logger.warning("embedding %d texts; later builds read the vector cache; %s", len(ordered), SLOW_EMBED_HINT)
        for start in range(0, len(ordered), PART):
            part = ordered[start : start + PART]
            cache.put(part, embedder.embed([missing[key] for key in part], mode))
            if is_long:
                logger.info("embedded texts %d to %d of %d", start + 1, start + len(part), len(ordered))
        found = cache.get(keys)
    return np.stack(found) if found else np.zeros((0, 0), dtype=np.float32)


def flag_truncated(embedder: Embedder, texts: Sequence[str], mode: InputMode) -> list[bool]:
    """Which texts the model truncates, by their count in its own tokenizer."""
    return [count > embedder.input_limit for count in embedder.count_tokens(texts, mode)]
