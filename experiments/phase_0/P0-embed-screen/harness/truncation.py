"""Truncation rates at 512 and 2,048 tokens per (model, workload, partition) (card: Input cap).

Counts are untruncated input lengths as each model would receive them: the arm's document prefix included, special
tokens included for the ONNX arms (their tokenizer.json), cl100k_base without specials for the frontier arm.
The cap actually applied is min(native limit, 2048): 512 for bge-small, 2,048 for the others.
Writes cache/truncation.json and prints a table.
"""
import json
import os
import sys

import tiktoken
from tokenizers import Tokenizer

HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.dirname(HERE)
UNITS = os.path.join(SUB, "cache", "units")
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from ortembed import model_dir  # noqa: E402

out = {}
for name in ("control", "long-context", "code-aware", "frontier"):
    arm = json.load(open(os.path.join(SUB, "arms", name, "arm.json")))
    if arm["kind"] == "onnx":
        tok = Tokenizer.from_file(os.path.join(model_dir(os.path.join(SUB, "cache", "models"), arm), "tokenizer.json"))
        tok.no_truncation()
        tok.no_padding()
        count = lambda ts: [len(e.ids) for e in tok.encode_batch(ts)]  # noqa: E731
    else:
        enc = tiktoken.get_encoding(arm["tokenizer"])
        count = lambda ts: [len(t) for t in enc.encode_batch(ts, disallowed_special=())]  # noqa: E731
    cap = min(int(arm["native_max"]), 2048)
    for w in ("w-guru", "w-rest"):
        for p in ("window-512", "operation", "leaf"):
            texts = [arm["doc_prefix"] + json.loads(line)["text"] for line in open(os.path.join(UNITS, "%s.%s.jsonl" % (w, p)))]
            n = count(texts)
            k = "%s|%s|%s" % (name, w, p)
            out[k] = {"n": len(n), "cap": cap, "over_512": sum(x > 512 for x in n), "over_2048": sum(x > 2048 for x in n),
                      "rate_512": sum(x > 512 for x in n) / len(n), "rate_2048": sum(x > 2048 for x in n) / len(n),
                      "truncated_at_cap": sum(x > cap for x in n) / len(n), "max": max(n),
                      "median": sorted(n)[len(n) // 2]}
            print("%-40s n=%6d cap=%4d >512 %6.2f%%  >2048 %6.2f%%  median %5d max %6d" % (
                k, len(n), cap, 100 * out[k]["rate_512"], 100 * out[k]["rate_2048"], out[k]["median"], out[k]["max"]),
                flush=True)
json.dump(out, open(os.path.join(SUB, "cache", "truncation.json"), "w"), indent=1)
