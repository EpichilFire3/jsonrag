"""nomic-embed-text-v1.5 behind the Embedder protocol, on harness/embedder_core.py (phase 0's ortembed routine, input
cap 8192): fp32 ONNX at the revision phase 0 pinned, attention-masked mean pooling, L2 normalised, with the
search_document: / search_query: prefixes. A cache key's text hash is of the text without the prefix; the mode
selects the prefix."""
import json
from collections.abc import Sequence

import numpy as np

from common import NOMIC, SUB, MAIN

ARM = json.load(open(MAIN / "experiments/phase_0/P0-embed-screen/arms/long-context/arm.json"))
assert ARM["revision"] == NOMIC[1] and ARM["model"] == NOMIC[0] and ARM["native_max"] == NOMIC[2]
PREFIX = {"document": ARM["doc_prefix"], "query": ARM["query_prefix"]}
MODELS_DIR = str(SUB / "cache" / "models")


class NomicEmbedder:
    def __init__(self, threads: int | None = None, providers=("CPUExecutionProvider",), tok_budget: int = 16384):
        from embedder_core import Embedder

        self._core = Embedder(ARM, MODELS_DIR, providers=providers, threads=threads, tok_budget=tok_budget)

    model = NOMIC[0]
    revision = NOMIC[1]
    input_limit = NOMIC[2]

    def count_tokens(self, texts: Sequence[str], mode) -> list[int]:
        return self._core.count([PREFIX[mode] + t for t in texts])

    def embed(self, texts: Sequence[str], mode, progress=None):
        return self._core.embed([PREFIX[mode] + t for t in texts], progress)
