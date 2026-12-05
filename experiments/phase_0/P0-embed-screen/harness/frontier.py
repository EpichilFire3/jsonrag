"""Frontier arm: openai/text-embedding-3-large through OpenRouter, provider {"data_collection": "deny"} on every
request, full 3072 dimensions. Run only through harness/openrouter.sh (it exports OPENROUTER_API_KEY into this
process; the key is never printed or written).

  frontier.py credits                       GET /api/v1/credits -> prints total_credits, total_usage, remaining
  frontier.py plan                          cl100k token totals per (workload, what) after the 2,048-token cap
  frontier.py embed <workload> <what> ...   <what>: window-512 | operation | leaf | queries
  frontier.py project                       logged cost so far -> projected total for every input in the plan

Inputs are truncated client-side at min(8191, 2048) cl100k_base tokens (card: Input cap). Requests are cached on disk
under cache/frontier/req/<sha256(model, dims, provider, batch texts)>.npz with the response vectors, so a rerun
costs nothing. Every paid response appends a row to costs.tsv (subrepo root) with usage.cost. The run refuses to
send a request once the logged total reaches the cap (USD 1.50).
"""
import base64
import concurrent.futures as cf
import datetime
import hashlib
import json
import os
import sys
import threading
import time

import numpy as np
import requests
import tiktoken

HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
UNITS = os.path.join(SUB, "cache", "units")
MAIN = os.environ.get("MAIN_REPO", "/home/sahil/projects/jsonrag")
CORPUS = os.path.join(MAIN, "eval", "corpus", "data")
ARM = json.load(open(os.path.join(SUB, "arms", "frontier", "arm.json")))
EXPECTED = json.load(open(os.path.join(HERE, "units.sha256.json")))
CAP_TOKENS = min(int(ARM["native_max"]), 2048)
DIMS = int(ARM["dimensions"])
SPEND_CAP = 1.50
URL = "https://openrouter.ai/api/v1"
COSTS = os.path.join(SUB, "costs.tsv")
REQ = os.path.join(SUB, "cache", "frontier", "req")
OUT = os.path.join(SUB, "cache", "emb", "frontier")
ENC = tiktoken.get_encoding(ARM["tokenizer"])
BATCH_N, BATCH_TOK, WORKERS = 128, 60000, 6
PLAN = [("w-guru", "window-512"), ("w-guru", "operation"), ("w-guru", "leaf"), ("w-guru", "queries"),
        ("w-rest", "window-512"), ("w-rest", "operation"), ("w-rest", "leaf"), ("w-rest", "queries")]
_lock = threading.Lock()


def headers():
    return {"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"], "Content-Type": "application/json"}


def logged_total():
    if not os.path.exists(COSTS):
        return 0.0
    rows = [line.rstrip("\n").split("\t") for line in open(COSTS)][1:]
    return sum(float(r[6]) for r in rows if r[6] not in ("", "None"))


def inputs(workload, what):
    if what == "queries":
        qs = [json.loads(line) for line in open(os.path.join(CORPUS, workload, "queries.jsonl"))]
        texts = [ARM["query_prefix"] + q["query"] for q in qs]
        ids = [q["id"] for q in qs]
    else:
        path = os.path.join(UNITS, "%s.%s.jsonl" % (workload, what))
        if hashlib.sha256(open(path, "rb").read()).hexdigest() != EXPECTED["%s.%s" % (workload, what)]:
            raise SystemExit("units hash mismatch %s" % path)
        us = [json.loads(line) for line in open(path)]
        texts = [ARM["doc_prefix"] + u["text"] for u in us]
        ids = [u["id"] for u in us]
    toks = ENC.encode_batch(texts, disallowed_special=())
    full = [len(t) for t in toks]
    texts = [ENC.decode(t[:CAP_TOKENS]) if len(t) > CAP_TOKENS else s for s, t in zip(texts, toks)]
    return ids, texts, full


def batches(texts, ntoks):
    out, cur, ct = [], [], 0
    for i, n in enumerate(ntoks):
        n = min(n, CAP_TOKENS)
        if cur and (len(cur) >= BATCH_N or ct + n > BATCH_TOK):
            out.append(cur)
            cur, ct = [], 0
        cur.append(i)
        ct += n
    if cur:
        out.append(cur)
    return out


def call(workload, what, bi, texts):
    body = {"model": ARM["model"], "input": texts, "dimensions": DIMS, "encoding_format": "float",
            "provider": ARM["provider"]}
    key = hashlib.sha256(json.dumps([ARM["model"], DIMS, ARM["provider"], texts]).encode()).hexdigest()
    path = os.path.join(REQ, key + ".npz")
    if os.path.exists(path):
        return np.load(path)["v"], None
    with _lock:
        if logged_total() >= SPEND_CAP:
            raise RuntimeError("spend cap reached: logged total >= USD %.2f" % SPEND_CAP)
    for attempt in range(6):
        r = requests.post(URL + "/embeddings", headers=headers(), json=body, timeout=180)
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(2 ** attempt)
            continue
        break
    if r.status_code != 200:
        raise RuntimeError("HTTP %d: %s" % (r.status_code, r.text[:400]))
    j = r.json()
    if "data" not in j:
        raise RuntimeError("no data in response: %s" % json.dumps(j)[:400])
    data = sorted(j["data"], key=lambda d: d["index"])
    if len(data) != len(texts):
        raise RuntimeError("got %d vectors for %d inputs" % (len(data), len(texts)))
    rows = []
    for d in data:
        emb = d["embedding"]
        if isinstance(emb, str):
            emb = np.frombuffer(base64.b64decode(emb), dtype=np.float32)
        rows.append(np.asarray(emb, dtype=np.float32))
    v = np.stack(rows)
    if v.shape[1] != DIMS:
        raise RuntimeError("dimension %d != %d" % (v.shape[1], DIMS))
    u = j.get("usage") or {}
    with _lock:
        new = not os.path.exists(COSTS)
        with open(COSTS, "a") as f:
            if new:
                f.write("ts\tarm\tworkload\twhat\tbatch\tn_inputs\tcost_usd\tprompt_tokens\tprovider\tmodel\tid\n")
            f.write("\t".join(str(x) for x in (datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                                                "frontier", workload, what, bi, len(texts), u.get("cost"),
                                                u.get("prompt_tokens"), j.get("provider"), j.get("model"),
                                                j.get("id"))) + "\n")
    os.makedirs(REQ, exist_ok=True)
    np.savez(path, v=v, usage=json.dumps(u), provider=str(j.get("provider")))
    return v, u


def embed(workload, what):
    ids, texts, full = inputs(workload, what)
    bs = batches(texts, full)
    res = [None] * len(texts)
    t0 = time.time()
    done = [0]

    def work(bi):
        v, _ = call(workload, what, bi, [texts[i] for i in bs[bi]])
        for i, row in zip(bs[bi], v):
            res[i] = row
        done[0] += 1
        if done[0] % 50 == 0:
            print("  %s %s %d/%d batches %.0fs logged USD %.4f" % (workload, what, done[0], len(bs), time.time() - t0,
                                                                     logged_total()), flush=True)
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for f in cf.as_completed([ex.submit(work, bi) for bi in range(len(bs))]):
            f.result()
    v = np.stack(res).astype(np.float32)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    os.makedirs(OUT, exist_ok=True)
    np.save(os.path.join(OUT, "%s.%s.npy" % (workload, what)), v)
    json.dump({"arm": "frontier", "model": ARM["model"], "dims": DIMS, "provider_request": ARM["provider"],
               "workload": workload, "what": what, "n": len(ids), "cap_tokens": CAP_TOKENS,
               "over_512": sum(1 for n in full if n > 512), "over_2048": sum(1 for n in full if n > 2048),
               "tokens_sent": sum(min(n, CAP_TOKENS) for n in full), "batches": len(bs), "seconds": time.time() - t0,
               "ids_sha256": hashlib.sha256("\n".join(ids).encode()).hexdigest()},
              open(os.path.join(OUT, "%s.%s.json" % (workload, what)), "w"), indent=1)
    print("done frontier", workload, what, len(ids), "logged USD %.4f" % logged_total(), flush=True)


def main():
    cmd = sys.argv[1]
    if cmd == "credits":
        r = requests.get(URL + "/credits", headers=headers(), timeout=60)
        d = r.json().get("data", {})
        print(json.dumps({"total_credits": d.get("total_credits"), "total_usage": d.get("total_usage"),
                          "remaining": (d.get("total_credits") or 0) - (d.get("total_usage") or 0),
                          "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}))
    elif cmd in ("plan", "project"):
        tot = {}
        for w, what in PLAN:
            _, _, full = inputs(w, what)
            tot["%s.%s" % (w, what)] = sum(min(n, CAP_TOKENS) for n in full)
        allt = sum(tot.values())
        out = {"tokens": tot, "total_tokens": allt, "list_price_usd": allt * 0.13 / 1e6}
        if cmd == "project":
            spent = logged_total()
            rows = [line.rstrip("\n").split("\t") for line in open(COSTS)][1:]
            sent = sum(int(r[7]) for r in rows if r[7] not in ("", "None"))
            out.update({"logged_usd": spent, "logged_tokens": sent,
                        "projected_total_usd": spent / sent * allt if sent else None})
        print(json.dumps(out, indent=1))
    elif cmd == "embed":
        w = sys.argv[2]
        for what in sys.argv[3:]:
            embed(w, what)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
# Edit: `json-rag -> jsonrag for consistency`
