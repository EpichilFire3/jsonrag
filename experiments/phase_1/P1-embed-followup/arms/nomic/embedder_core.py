"""One embedding routine for every ONNX arm, identical on this machine and on Kaggle (self-contained: numpy,
onnxruntime, tokenizers only).

It reproduces fastembed 0.9.1's handling of the same model files: tokenizer.json, truncation at the cap,
right padding with the model's pad id, token_type_ids all zero when the graph takes them, output 0 as the
token states, then CLS (bge) or attention-masked mean (nomic, jina) pooling, then L2 normalisation.
check_fastembed.py confirms the match on a sample.

Cap: min(native_max, CAP=8192) tokens, special tokens and prefix included (this file is phase 0's
ortembed.py with CAP raised from 2048 to 8192 and a longest-first order in embed()).
"""
import hashlib
import json
import os

import numpy as np

CAP = 8192  # P1-embed-followup: the card sets nomic's input at its native 8192 (phase 0 capped at 2,048)


def model_dir(root, arm):
    return os.path.join(root, "%s@%s" % (arm["repo"].replace("/", "__"), arm["revision"]))


def cache_key(arm, cap, text):
    return hashlib.sha256(("%s@%s/%s|cap=%d\0%s" % (arm["repo"], arm["revision"], arm["onnx_file"], cap, text))
                          .encode()).hexdigest()


class Embedder:
    def __init__(self, arm, root, providers=("CPUExecutionProvider",), threads=None, tok_budget=16384,
                 attn_budget=2 * 2048 * 2048):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.arm = arm
        d = model_dir(root, arm)
        self.cap = min(int(arm["native_max"]), CAP)
        cfg = json.load(open(os.path.join(d, "config.json")))
        tcfg = json.load(open(os.path.join(d, "tokenizer_config.json")))
        tml = tcfg.get("model_max_length")
        if isinstance(tml, int) and tml < 10 ** 6 and tml != int(arm["native_max"]):
            raise SystemExit("native_max %s in arm.json differs from tokenizer_config model_max_length %s"
                             % (arm["native_max"], tml))
        self.tok = Tokenizer.from_file(os.path.join(d, "tokenizer.json"))
        self.tok.no_padding()
        self.counter = Tokenizer.from_file(os.path.join(d, "tokenizer.json"))
        self.counter.no_padding()
        self.counter.no_truncation()
        self.tok.enable_truncation(max_length=self.cap)
        pad_tok = tcfg.get("pad_token")
        if isinstance(pad_tok, dict):
            pad_tok = pad_tok.get("content")
        pad_id = cfg.get("pad_token_id")
        if pad_id is None and pad_tok is not None:
            pad_id = self.tok.token_to_id(pad_tok)
        self.pad_id = int(pad_id or 0)
        so = ort.SessionOptions()
        if threads:
            so.intra_op_num_threads = int(threads)
            so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.sess = ort.InferenceSession(os.path.join(d, arm["onnx_file"]), so, providers=list(providers))
        self.inputs = {i.name for i in self.sess.get_inputs()}
        self.tok_budget = tok_budget
        self.attn_budget = attn_budget

    def count(self, texts):
        """Untruncated token counts, special tokens included, as the model would receive them."""
        return [len(e.ids) for e in self.counter.encode_batch(list(texts))]

    def _run(self, encs):
        L = max(len(e.ids) for e in encs)
        ids = np.full((len(encs), L), self.pad_id, dtype=np.int64)
        mask = np.zeros((len(encs), L), dtype=np.int64)
        for r, e in enumerate(encs):
            ids[r, :len(e.ids)] = e.ids
            mask[r, :len(e.ids)] = 1
        feed = {"input_ids": ids}
        if "attention_mask" in self.inputs:
            feed["attention_mask"] = mask
        if "token_type_ids" in self.inputs:
            feed["token_type_ids"] = np.zeros_like(ids)
        h = self.sess.run(None, feed)[0]
        if h.ndim == 2:
            v = h
        elif self.arm["pooling"] == "cls":
            v = h[:, 0]
        elif self.arm["pooling"] == "mean":
            m = mask[:, :, None].astype(h.dtype)
            v = (h * m).sum(axis=1) / np.clip(m.sum(axis=1), 1e-9, None)
        else:
            raise SystemExit("unknown pooling %r" % self.arm["pooling"])
        v = v.astype(np.float32)
        n = np.linalg.norm(v, axis=1, keepdims=True)
        if not np.isfinite(v).all() or (n == 0).any():
            raise SystemExit("non-finite or zero embedding")
        return v / n

    def embed(self, texts, progress=None):
        """Embed full texts (prefix already applied). Longest first, so an out-of-memory batch fails at the start;
        batches stay under token and attention budgets of the batch's longest text."""
        texts = list(texts)
        encs = self.tok.encode_batch(texts)
        order = sorted(range(len(texts)), key=lambda i: -len(encs[i].ids))
        res = [None] * len(texts)
        j = 0
        done = 0
        while j < len(order):
            L = len(encs[order[j]].ids)
            n = 1
            while j + n < len(order) and n < 512 and (n + 1) * L <= self.tok_budget and (n + 1) * L * L <= self.attn_budget:
                n += 1
            batch = order[j:j + n]
            vecs = self._run([encs[i] for i in batch])
            for i, v in zip(batch, vecs):
                res[i] = v
            j += n
            done += n
            if progress:
                progress(done, len(texts))
        return np.stack(res) if texts else np.zeros((0, 0), dtype=np.float32)
