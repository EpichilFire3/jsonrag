"""The local embedder: a model's ONNX files run directly through onnxruntime at a pinned Hugging Face
revision. fastembed is not used because it does not pin revisions and would be a second code path
on the GPU."""

import json
import re
from collections.abc import Mapping, Sequence
from itertools import batched
from typing import Literal

import numpy as np
import onnxruntime
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

from jsonrag.contracts import InputMode
from jsonrag.protocols import Embedder, Vectors

Provider = Literal["cpu", "cuda"]
_PROVIDER_NAMES: dict[Provider, str] = {"cpu": "CPUExecutionProvider", "cuda": "CUDAExecutionProvider"}
_BATCH = 32

# Every recorded run before 2026-12-02 (phases 0 to 3, and the first hybrid experiment of
# docs/experiments/core-defaults.md) embedded with bge-small at this revision, read without a prefix. LocalEmbedder's
# own defaults stay on it so those runs rerun at HEAD.
BGE_SMALL = "BAAI/bge-small-en-v1.5"
BGE_SMALL_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"

# The product's default from 2026-12-02, chosen for value over the larger models: W-BIG recall@10 0.722 against
# bge-small's 0.652 at 1.21 times its CPU build (docs/experiments/core-defaults.md has the experiment and the options).
# Its model card's instruction goes on queries only, as the screen ran it. Runs before that date used bge-small, above.
BGE_BASE = "BAAI/bge-base-en-v1.5"
BGE_BASE_REVISION = "a5beb1e3e68b9ab74eb54cfd186867f64f240e1a"
BGE_BASE_PREFIXES: Mapping[InputMode, str] = {
    "document": "",
    "query": "Represent this sentence for searching relevant passages: ",
}

NO_PREFIXES: Mapping[InputMode, str] = {"document": "", "query": ""}
# A cache key hashes the text before its prefix, so a model and revision that serve two prefix rules would share keys
# across different vectors. A pinned pair therefore accepts only its own rule.
_PINNED_PREFIXES: dict[tuple[str, str], Mapping[InputMode, str]] = {(BGE_BASE, BGE_BASE_REVISION): BGE_BASE_PREFIXES}


class LocalEmbedder(Embedder):
    """CLS-pooled, L2-normalised vectors, the pooling the BGE models are trained with. By default the
    model reads the text exactly as given in both modes (phase 0's control arm used no query prefix).
    `prefixes` are prepended inside the embedder, as HttpEmbedder does, so a cache key's text hash is
    of the text before its prefix."""

    def __init__(
        self,
        model: str = BGE_SMALL,
        revision: str = BGE_SMALL_REVISION,
        *,
        provider: Provider = "cpu",
        prefixes: Mapping[InputMode, str] = NO_PREFIXES,
    ) -> None:
        # A branch or tag moves under a fixed cache key, so only an immutable commit is accepted.
        if not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError(f"revision must be a 40-hex commit hash, got {revision!r}")
        if prefixes != _PINNED_PREFIXES.get((model, revision), NO_PREFIXES):
            raise ValueError(f"{model} at {revision} is pinned with other prefixes than {dict(prefixes)}")
        self._model, self._revision = model, revision
        self._provider: Provider = provider
        self._prefixes = prefixes

        def fetch(name: str) -> str:
            return hf_hub_download(model, name, revision=revision)

        with open(fetch("config.json")) as config:
            self._limit: int = json.load(config)["max_position_embeddings"]
        # Truncation is the model's own: the encoder cuts at the limit and keeps the closing special
        # token; the counter reads the whole text, so a count past the limit shows the truncation.
        self._counter = Tokenizer.from_file(fetch("tokenizer.json"))
        self._counter.no_truncation()
        self._counter.no_padding()
        self._encoder = Tokenizer.from_file(fetch("tokenizer.json"))
        self._encoder.enable_truncation(max_length=self._limit)
        self._encoder.enable_padding()
        wanted = _PROVIDER_NAMES[provider]
        # The CPU arena keeps the largest activations any call needed and fragments as input lengths vary: filling
        # W-GURU's windows shortest first grew it to 2.9 GB resident. Without it a call's memory is freed when it ends;
        # vectors are bit-identical either way (measured).
        options = onnxruntime.SessionOptions()
        options.enable_cpu_mem_arena = False
        self._session = onnxruntime.InferenceSession(fetch("onnx/model.onnx"), options, providers=[wanted])
        # onnxruntime falls back to the CPU without error, which would make a "cuda" run silently slow.
        if self._session.get_providers()[0] != wanted:
            raise RuntimeError(f"{wanted} is not available: onnxruntime runs {self._session.get_providers()}")
        self._inputs = [node.name for node in self._session.get_inputs()]

    @property
    def model(self) -> str:
        return self._model

    @property
    def revision(self) -> str:
        return self._revision

    @property
    def provider(self) -> Provider:
        return self._provider

    @property
    def input_limit(self) -> int:
        return self._limit

    def count_tokens(self, texts: Sequence[str], mode: InputMode) -> list[int]:
        # Encodings of a whole partition held at once ran a 7 GB machine out of memory (224,017 texts), so
        # only one batch's encodings are alive at a time, as in embed.
        prefixed = self._add_prefix(texts, mode)
        return [len(e.ids) for batch in batched(prefixed, _BATCH) for e in self._counter.encode_batch(list(batch))]

    def embed(self, texts: Sequence[str], mode: InputMode) -> Vectors:
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        # A batch is padded to its longest text, and a build's view texts alternate short and long: github_api's
        # 789,936 real tokens were fed as 1,939,584 in text order and 797,344 sorted (256 texts: 125 s against 58 s,
        # vectors identical). The model cuts at its limit, so that is the length a text costs. Longest first, so an
        # out-of-memory batch fails at the start. Only the lengths are kept from the counting pass, never encodings.
        cost = np.minimum(self.count_tokens(texts, mode), self._limit)
        order = np.argsort(-cost, kind="stable")
        prefixed = self._add_prefix(texts, mode)
        sorted_texts = [prefixed[i] for i in order]
        vectors = np.concatenate([self._embed_batch(batch) for batch in batched(sorted_texts, _BATCH)])
        in_order = np.empty_like(vectors)
        in_order[order] = vectors
        return in_order

    def _add_prefix(self, texts: Sequence[str], mode: InputMode) -> list[str]:
        return [f"{self._prefixes[mode]}{text}" for text in texts]

    def _embed_batch(self, texts: Sequence[str]) -> Vectors:
        encodings = self._encoder.encode_batch(list(texts))
        columns = {
            "input_ids": [e.ids for e in encodings],
            "attention_mask": [e.attention_mask for e in encodings],
            "token_type_ids": [e.type_ids for e in encodings],
        }
        hidden = self._session.run(None, {name: np.array(columns[name], dtype=np.int64) for name in self._inputs})[0]
        cls = hidden[:, 0].astype(np.float32)
        return cls / np.linalg.norm(cls, axis=1, keepdims=True)


def default_embedder(*, provider: Provider = "cpu") -> LocalEmbedder:
    """The product's default embedder: bge-base at its pinned revision with its query instruction. Runs recorded before
    2026-12-02 used bge-small (LocalEmbedder's own defaults)."""
    return LocalEmbedder(BGE_BASE, BGE_BASE_REVISION, provider=provider, prefixes=BGE_BASE_PREFIXES)
