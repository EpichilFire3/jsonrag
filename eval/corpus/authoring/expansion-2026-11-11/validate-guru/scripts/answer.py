"""Answerability pass (VALIDATION.md section 2) for W-GURU query sets.

python3 -I answer.py --model ID [--sets s1,s2] [--ids a,b] [--limit N] [--workers K] [--cap USD]
Default sets: batch 1 (existing + author-guru-existing-claude + author-guru-existing-author2).
Appends to ../answerability.jsonl (skips ids already there) and ../costs.tsv.
The key is read from keys.env and never printed. The gold is never shown to the model.
"""
import argparse, json, os, re, sys, time, threading, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import VDIR, BATCH1, load_sets

KEYS = "/home/sahil/.config/json-rag/keys.env"
lock = threading.Lock()


def key():
    for line in open(KEYS):
        line = line.strip()
        if line.startswith("OPENROUTER_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("no key")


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
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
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


def _tmpl_re(path):
    out, i = "", 0
    for m in re.finditer(r"\{[^}]+\}", path):
        out += re.escape(path[i:m.start()])
        whole = (m.start() == 0 or path[m.start() - 1] == "/") and (m.end() == len(path) or path[m.end()] == "/")
        out += "[^/]+" if whole else "[^/]*"
        i = m.end()
    return re.compile("^" + out + re.escape(path[i:]) + "$")


def resolve(picks, listed):
    """Map picks to listed operations. The model sometimes fills path parameters, appends a query
    string, drops a trailing slash (e.g. /api/classes/wizard/features), or gives the wrong method for a
    path that has a single listed operation. Such a pick is mapped to the listed template with the same
    method that matches it (most literal template wins), else to the path's only operation.
    Unmatched picks are kept as-is."""
    lset = set(listed)
    out = []
    for m, p in picks:
        p = p.split(" | ", 1)[0].strip()  # the model sometimes copies the whole listed line
        if (m, p) in lset:
            out.append((m, p)); continue
        bare = p.split("?", 1)[0]
        if (m, bare) in lset:
            out.append((m, bare)); continue
        def match(lp, b):
            return lp == b or _tmpl_re(lp).match(b) or lp.rstrip("/") == b.rstrip("/") or _tmpl_re(lp.rstrip("/")).match(b.rstrip("/"))
        cands = [(len(re.sub(r"\{[^}]+\}", "", lp)), lp) for lm, lp in listed if lm == m and match(lp, bare)]
        if cands:
            out.append((m, max(cands)[1])); continue
        # wrong method on a listed path: map only when exactly one operation has that path
        other = [(lm, lp) for lm, lp in listed if match(lp, bare)]
        paths = {lp for _, lp in other}
        if len(paths) == 1 and len(other) == 1:
            out.append(other[0]); continue
        out.append((m, p))
    seen, ded = set(), []
    for o in out:
        if o not in seen:
            seen.add(o); ded.append(o)
    return ded


def listed_ops(doc):
    return [tuple(l.split(" | ")[0].split(" ", 1)) for l in open(os.path.join(VDIR, "ops", doc + ".txt"))]


def flagged(q, picks):
    ps = set(picks)
    miss = []
    for i, g in enumerate(q["gold_ops"]):
        ok = {norm(*g)} | {norm(*e) for e in (q["equiv"][i] if i < len(q["equiv"]) else [])}
        if not (ok & ps):
            miss.append(g)
    return bool(miss), miss


def call(model, k, system, user, retries=3):
    body = {"model": model, "temperature": 0, "max_tokens": 400,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "provider": {"data_collection": "deny", "sort": "price"},
            "usage": {"include": True}, "reasoning": {"enabled": False}}
    err = None
    for a in range(retries):
        try:
            req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",
                                         data=json.dumps(body).encode(),
                                         headers={"Authorization": f"Bearer {k}", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                d = json.load(r)
            if "choices" not in d:
                raise RuntimeError(str(d)[:300])
            return d
        except Exception as e:
            err = f"{e} {e.read()[:300]!r}" if hasattr(e, "read") else e
            print("retry", a, err, file=sys.stderr)
            time.sleep(3 * (a + 1))
    raise RuntimeError(f"failed: {err}")


def spent():
    p = os.path.join(VDIR, "costs.tsv")
    if not os.path.exists(p):
        return 0.0
    return sum(float(l.split("\t")[4]) for l in open(p).read().splitlines()[1:] if l.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--sets", default=",".join(BATCH1))
    ap.add_argument("--ids")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--cap", type=float, default=1.40)  # cumulative over costs.tsv (both batches)
    ap.add_argument("--batch", type=int)
    a = ap.parse_args()
    k = key()
    qs = load_sets(a.sets.split(","))
    out = os.path.join(VDIR, "answerability.jsonl")
    done = {json.loads(l)["id"] for l in open(out)} if os.path.exists(out) else set()
    if a.ids:
        want = set(a.ids.split(","))
        qs = [q for q in qs if q["id"] in want]
    qs = [q for q in qs if q["id"] not in done]
    if a.limit:
        qs = qs[: a.limit]
    cpath = os.path.join(VDIR, "costs.tsv")
    if not os.path.exists(cpath):
        open(cpath, "w").write("id\tmodel\tprompt_tokens\tcached_tokens\tcost\tcompletion_tokens\tprovider\n")
    ops = {q["doc"]: open(os.path.join(VDIR, "ops", q["doc"] + ".txt")).read().rstrip("\n") for q in qs}

    def one(q):
        if spent() >= a.cap:
            print("cap reached; skip", q["id"], file=sys.stderr)
            return
        d = call(a.model, k, SYS.format(ops=ops[q["doc"]]), q["query"])
        text = d["choices"][0]["message"].get("content") or ""
        try:
            raw_picks = parse(text)
        except Exception:
            raw_picks = []
        picks = resolve(raw_picks, listed_ops(q["doc"]))
        fl, miss = flagged(q, picks)
        u = d.get("usage", {})
        cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
        with lock:
            with open(cpath, "a") as f:
                f.write(f"{q['id']}\t{d.get('model')}\t{u.get('prompt_tokens')}\t{cached}\t{u.get('cost', 0)}\t{u.get('completion_tokens')}\t{d.get('provider')}\n")
            with open(out, "a") as f:
                f.write(json.dumps({"id": q["id"], "set": q["set"], "doc": q["doc"], "style": q["style"],
                                    "kind": q["kind"], "author": q["author"], "is_new": q["is_new"],
                                    "model": d.get("model"), "picks": picks, "picks_raw": raw_picks, "flagged": fl, "missing_gold": miss,
                                    "raw": text if not picks else None,
                                    **({"batch": a.batch} if a.batch else {})}) + "\n")
        print(q["id"], "FLAG" if fl else "ok", u.get("prompt_tokens"), cached, u.get("cost"), flush=True)

    by_doc = {}
    for q in qs:
        by_doc.setdefault(q["doc"], []).append(q)
    for doc, group in by_doc.items():  # warm each doc's prefix once, then parallel
        one(group[0])
        with ThreadPoolExecutor(a.workers) as ex:
            list(ex.map(one, group[1:]))
    print("spent_total", round(spent(), 6))


if __name__ == "__main__":
    main()
