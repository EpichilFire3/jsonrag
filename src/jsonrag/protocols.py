"""Behaviour contracts of the frozen tier: set to 1.0 before the first recorded run, and changed after
that only by a major version bump with a note."""

import asyncio
from collections.abc import Sequence
from typing import NamedTuple, Protocol

import numpy as np
from numpy.typing import NDArray
from pydantic import JsonValue

from jsonrag.contracts import InputMode, Sha256, UnitGraph

Vectors = NDArray[np.float32]


class Adapter(Protocol):
    """The one class per family that knows the family's structure. Its key sets and precedence are
    data, so family rules never become code branches elsewhere."""

    @property
    def family(self) -> str: ...

    @property
    def filterable_keys(self) -> frozenset[str]: ...

    @property
    def embeddable_keys(self) -> frozenset[str]: ...

    @property
    def embeddable_precedence(self) -> tuple[str, ...]: ...

    def detect(self, document: JsonValue) -> str | None:
        """The family version the document declares, or None when it declares none this adapter reads."""
        ...

    def build(self, document: JsonValue, uri: str, sha256: str) -> UnitGraph:
        """The complete unit graph, every pointer into the document as given, never a converted copy."""
        ...


class Embedder(Protocol):
    """One model at one pinned revision."""

    @property
    def model(self) -> str: ...

    @property
    def revision(self) -> str: ...

    @property
    def input_limit(self) -> int:
        """Tokens the model reads; longer input is truncated by the model, never split."""
        ...

    def count_tokens(self, texts: Sequence[str], mode: InputMode) -> list[int]:
        """In the model's own tokenizer, special tokens and the mode's input prefix included."""
        ...

    def embed(self, texts: Sequence[str], mode: InputMode) -> Vectors:
        """One float32 row per text."""
        ...

    async def aembed(self, texts: Sequence[str], mode: InputMode) -> Vectors:
        """embed, run in a thread. An async-native implementation overrides it."""
        return await asyncio.to_thread(self.embed, texts, mode)


class CacheKey(NamedTuple):
    model: str
    revision: str
    input_mode: InputMode
    sha256: Sha256  # of the exact input text


class EmbeddingCache(Protocol):
    """Content-addressed vectors. A key differing in any part, revision and input mode included, is
    a different entry."""

    def get(self, keys: Sequence[CacheKey]) -> list[NDArray[np.float32] | None]: ...

    def put(self, keys: Sequence[CacheKey], vectors: Vectors) -> None: ...


# Kept beside the classes rather than on them: an attribute of a Protocol becomes a member every
# implementation would have to define.
VERSIONS: dict[type, str] = {Adapter: "1.0.0", Embedder: "1.0.0", EmbeddingCache: "1.0.0"}
