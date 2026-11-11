"""Answerability pass (VALIDATION.md section 2) for the W-BIG author sets.

python3 -I answer.py --model ID [--ids id1,id2] [--limit N] [--workers K] [--cap USD]
Appends to ../answerability.jsonl (skips ids already there) and ../costs.tsv.
Key read from keys.env; never printed.
"""
import argparse, json, os, re, sys, time, threading, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
VDIR = os.path.normpath(os.path.join(HERE, ".."))
QG = os.path.normpath(os.path.join(VDIR, ".."))
SETS = ["author-big-stripe", "author-big-github", "author-big-k8s"]
KEYS = "/home/sahil/.config/json-rag/keys.env"
lock = threading.Lock()


def key():
    for line in open(KEYS):
        line = line.strip()
        if line.startswith("OPENROUTER_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("no key")


def load_queries():
    rows = []
    for s in SETS:
        eq = {json.loads(l)["id"]: json.loads(l)["equiv"] for l in open(os.path.join(QG, s, "gold_equiv.jsonl"))}
        meta = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(QG, s, "query_meta.jsonl"))}
        for l in open(os.path.join(QG, s, "queries.jsonl")):
            q = json.loads(l)
            q["equiv"] = eq[q["id"]]
            q["kind"] = meta[q["id"]]["kind"]
            q["author"] = meta[q["id"]]["author"]
            q["set"] = s
            rows.append(q)
    return rows


SYS = """You are given the complete list of operations of one HTTP API, one per line, in the form
"METHOD path | operationId | summary".

OPERATIONS:
{ops}

Task: the user will send a developer's request. Choose the operations from the list above that best
answer it: up to 5, best first. If the request needs two operations, include all that are needed.
Copy METHOD and path exactly as listed. Reply with JSON only, no prose:
{{"ops": [["METHOD", "/path"], ...]}}"""


def norm(m, p):
    return (str(m).strip().upper(), str(p).strip())


def parse(text):
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        d = json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, re.S)
        d = json.loads(m.group(0)) if m else {"ops": []}
    out = []
    for o in d.get("ops", []):
        if isinstance(o, (list, tuple)) and len(o) >= 2:
            out.append(norm(o[0], o[1]))
        elif isinstance(o, str):
            parts = o.split(None, 1)
            if len(parts) == 2:
                out.append(norm(parts[0], parts[1].split(" | ")[0]))
        elif isinstance(o, dict):
            out.append(norm(o.get("method", ""), o.get("path", "")))
    return out[:5]


def flagged(q, picks):
    ps = set(picks)
    miss = []
    for i, g in enumerate(q["gold_ops"]):
        ok = {norm(*g)} | {norm(*e) for e in (q["equiv"][i] if i < len(q["equiv"]) else [])}
        if not (ok & ps):
            miss.append(g)
    return bool(miss), miss


def call(model, k, system, user, retries=3):
    body = {
        "model": model,
        "temperature": 0,
        "max_tokens": 400,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "provider": {"data_collection": "deny", "sort": "price"},
        "usage": {"include": True},
        "reasoning": {"enabled": False},
    }
    for a in range(retries):
        try:
            req = urllib.request.Request(
                "https://openrouter.ai/api/v1/chat/completions",
                data=json.dumps(body).encode(),
                headers={"Authorization": f"Bearer {k}", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                d = json.load(r)
            if "choices" not in d:
                raise RuntimeError(str(d)[:300])
            return d
        except Exception as e:
            err = e
            if hasattr(e, "read"):
                err = f"{e} {e.read()[:300]!r}"
            print("retry", a, err, file=sys.stderr)
            time.sleep(3 * (a + 1))
    raise RuntimeError(f"failed: {err}")


def spent():
    p = os.path.join(VDIR, "costs.tsv")
    if not os.path.exists(p):
        return 0.0
    tot = 0.0
    for l in open(p).read().splitlines()[1:]:
        tot += float(l.split("\t")[4])
    return tot


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--ids")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--cap", type=float, default=1.45)
    a = ap.parse_args()
    k = key()
    qs = load_queries()
    out = os.path.join(VDIR, "answerability.jsonl")
    done = set()
    if os.path.exists(out):
        done = {json.loads(l)["id"] for l in open(out)}
    if a.ids:
        want = a.ids.split(",")
        qs = [q for q in qs if q["id"] in want]
    qs = [q for q in qs if q["id"] not in done]
    if a.limit:
        qs = qs[: a.limit]
    cpath = os.path.join(VDIR, "costs.tsv")
    if not os.path.exists(cpath):
        open(cpath, "w").write("id\tmodel\tprompt_tokens\tcached_tokens\tcost\tcompletion_tokens\tprovider\n")
    ops = {}
    for q in qs:
        if q["doc"] not in ops:
            ops[q["doc"]] = open(os.path.join(VDIR, "ops", q["doc"].replace(".json", ".txt"))).read().rstrip("\n")

    def one(q):
        if spent() >= a.cap:
            print("cap reached; skip", q["id"], file=sys.stderr)
            return
        d = call(a.model, k, SYS.format(ops=ops[q["doc"]]), q["query"])
        text = d["choices"][0]["message"].get("content") or ""
        try:
            picks = parse(text)
        except Exception:
            picks = []
        fl, miss = flagged(q, picks)
        u = d.get("usage", {})
        cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
        with lock:
            with open(cpath, "a") as f:
                f.write(f"{q['id']}\t{d.get('model')}\t{u.get('prompt_tokens')}\t{cached}\t{u.get('cost', 0)}\t{u.get('completion_tokens')}\t{d.get('provider')}\n")
            with open(out, "a") as f:
                f.write(json.dumps({"id": q["id"], "doc": q["doc"], "style": q["style"], "kind": q["kind"],
                                    "author": q["author"], "model": d.get("model"), "picks": picks,
                                    "flagged": fl, "missing_gold": miss, "raw": text if not picks else None}) + "\n")
        print(q["id"], "FLAG" if fl else "ok", u.get("prompt_tokens"), cached, u.get("cost"), flush=True)

    # warm each doc's prefix with one sequential call, then run the rest in parallel per doc
    by_doc = {}
    for q in qs:
        by_doc.setdefault(q["doc"], []).append(q)
    for doc, group in by_doc.items():
        one(group[0])
        with ThreadPoolExecutor(a.workers) as ex:
            list(ex.map(one, group[1:]))
    print("spent_total", round(spent(), 6))


if __name__ == "__main__":
    main()
