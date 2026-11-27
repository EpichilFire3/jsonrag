"""Which texts each model still has to embed: per workload and model, the unique dense-member document texts of the
card's cells and the workload's queries, the cache lookups the scorer will make, and the misses. Writes
cache/inventory.json and, for the models that embed, cache/jobs/<model>.<workload>.<mode>.jsonl (the misses)."""
import json
import sys
import time

import tiktoken

from common import *  # noqa: F403

ENC = tiktoken.get_encoding("cl100k_base")


def clip_large(text: str) -> str:
    """P1's re-check clip: the text cut to the model's input limit in its own tokens (run.py CardRun._clip)."""
    limit = LARGE[2]
    ids = ENC.encode(text, disallowed_special=())
    clipped, cut = text, limit
    while len(ENC.encode(clipped, disallowed_special=())) > limit:
        clipped, cut = ENC.decode(ids[:cut]), max(cut - 8, 0)
    return clipped


PLAN = {
    "bge-small": {w: DENSE_BUILDS for w in WORKLOADS},
    "nomic": {w: DENSE_BUILDS for w in WORKLOADS},
    "3-large": {
        "w-big": DENSE_BUILDS,
        "w-guru": builds_for([CELLS[1], CELLS[7]]),
        "w-rest": builds_for([CELLS[1], CELLS[7], CELLS[5], CELLS[6]]),
    },
}

if __name__ == "__main__":
    only = sys.argv[1:] or list(WORKLOADS)
    c = cache()
    (SUB / "cache" / "jobs").mkdir(parents=True, exist_ok=True)
    inv = {}
    for w in only:
        t0 = time.time()
        corpus = Corpus(w)
        q_texts = [q.text for q in corpus.queries]
        print(w, "queries", len(q_texts), "files", len(corpus.graphs), "operations", corpus.n_operations,
              "load %.0fs" % (time.time() - t0), flush=True)
        per_build = {}
        for build in DENSE_BUILDS:
            per_build[build.id] = corpus.doc_texts(build)
        for model, plan in PLAN.items():
            if w not in plan:
                continue
            clip = clip_large if model == "3-large" else None
            docs = list(dict.fromkeys(t for b in plan[w] for t in per_build[b.id]))
            for mode, texts in (("document", docs), ("query", list(dict.fromkeys(q_texts)))):
                keys = keys_for(model, texts, mode, clip)
                found = c.get(keys)
                miss = [(t, k) for t, k, f in zip(texts, keys, found, strict=True) if f is None]
                inv[f"{model}.{w}.{mode}"] = {"unique": len(texts), "missing": len(miss)}
                print(f"  {model:9s} {w:7s} {mode:8s} unique {len(texts):6d} missing {len(miss):6d}", flush=True)
                if miss and model != "bge-small" or miss and model == "bge-small":
                    write_jsonl(SUB / "cache" / "jobs" / f"{model}.{w}.{mode}.jsonl",
                                [{"sha": k.sha256, "text": t} for t, k in miss])
        for build_id, texts in per_build.items():
            inv.setdefault("builds", {})[f"{w}.{build_id}"] = {"texts": len(texts), "unique": len(set(texts))}
    out = SUB / "cache" / "inventory.json"
    old = json.loads(out.read_text()) if out.exists() else {}
    old.update(inv)
    out.write_text(json.dumps(old, indent=1))
