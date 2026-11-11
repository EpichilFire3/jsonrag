"""The local embedder: a model's ONNX files run directly through onnxruntime at a pinned Hugging Face
revision. fastembed is not used because it does not pin revisions and would be a second code path
on the GPU."""
import json
from collections.abc import Sequence
from itertools import batched
from typing import Literal, get_args

import numpy as np
import onnxruntime
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

from jsonrag.contracts import InputMode
from jsonrag.protocols import Embedder, Vectors

Provider = Literal["cpu", "cuda"]
_PROVIDER_NAMES: dict[Provider, str] = {"cpu": "CPUExecutionProvider", "cuda": "CUDAExecutionProvider"}
_BATCH = 32

BGE_SMALL = "BAAI/bge-small-en-v1.5"
BGE_SMALL_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
# Only queries carry the instruction in the model card; documents are embedded as written.
BGE_PREFIXES: dict[InputMode, str] = {
    "document": "",
    "query": "Represent this sentence for searching relevant passages: ",
}


class LocalEmbedder(Embedder):
    """CLS-pooled, L2-normalised vectors, the pooling the BGE models are trained with."""

    def __init__(
        self,
        model: str = BGE_SMALL,
        revision: str = BGE_SMALL_REVISION,
        *,
        provider: Provider = "cpu",
        prefixes: dict[InputMode, str] = BGE_PREFIXES,
    ) -> None:
        if set(prefixes) != set(get_args(InputMode)):
            raise ValueError(f"prefixes must name every input mode, got {sorted(prefixes)}")
        self._model, self._revision, self._prefixes = model, revision, dict(prefixes)

        def fetch(name: str) -> str:
            return hf_hub_download(model, name, revision=revision)

        with open(fetch("config.json")) as config:
            self._limit: int = json.load(config)["max_position_embeddings"]
        # Truncation is the model's own: the encoder cuts at the limit and keeps the closing special
        # token; the counter reads the whole text, so a count past the limit shows the truncation.
        self._counter = Tokenizer.from_file(fetch("tokenizer.json"))
        self._counter.no_truncation()
        self._encoder = Tokenizer.from_file(fetch("tokenizer.json"))
        self._encoder.enable_truncation(max_length=self._limit)
        self._encoder.enable_padding()
        wanted = _PROVIDER_NAMES[provider]
        self._session = onnxruntime.InferenceSession(fetch("onnx/model.onnx"), providers=[wanted])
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
    def input_limit(self) -> int:
        return self._limit

    def count_tokens(self, texts: Sequence[str], mode: InputMode) -> list[int]:
        prefix = self._prefixes[mode]
        return [len(e.ids) for e in self._counter.encode_batch([prefix + t for t in texts])]

    def embed(self, texts: Sequence[str], mode: InputMode) -> Vectors:
        prefix = self._prefixes[mode]
        rows = [self._embed_batch([prefix + t for t in batch]) for batch in batched(texts, _BATCH)]
        return np.concatenate(rows) if rows else np.zeros((0, 0), dtype=np.float32)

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
