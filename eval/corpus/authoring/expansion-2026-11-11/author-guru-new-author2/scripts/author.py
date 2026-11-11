"""Second-author slice: one OpenRouter call per author2 slot of guru_new.jsonl (same settings as the guru_existing batch).

Usage (run with the P0-llm-screen venv python, which has httpx and ruamel.yaml):
  author.py check            # confirm the model id and price, read balance (before)
  author.py run N            # author the first N slots not yet done (dry run: N=5)
  author.py balance_after    # read balance (after)
  author.py assemble         # write queries.jsonl and query_meta.jsonl from calls.jsonl

The key is read from keys.env into this process only; it is never printed or written.
The model's query text is stored as returned, except for stripping surrounding whitespace and quotes.
"""
import json
import os
import sys
import time

import httpx
from ruamel.yaml import YAML

OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QG = os.path.dirname(OUT)
MAIN = os.path.abspath(os.path.join(QG, "..", "..", ".."))
BRIEFS = os.path.join(QG, "draw", "briefs", "guru_new.jsonl")
GURU = "/home/sahil/projects/json-rag-wt12/eval/corpus/data/w-guru"  # built in the ticket worktree, read-only
PRIOR_COSTS = os.path.join(QG, "author-guru-existing-author2", "costs.tsv")  # the cap is cumulative
KEYS = "/home/sahil/.config/json-rag/keys.env"

MODEL = "qwen/qwen3-235b-a22b-2507"
TEMPERATURE = 0.7
TOP_P = 0.95
MAX_TOKENS = 400
PROVIDER = {"data_collection": "deny", "sort": "price"}
HARD_CAP = 1.50

CALLS = os.path.join(OUT, "calls.jsonl")
COSTS = os.path.join(OUT, "costs.tsv")
BALANCE = os.path.join(OUT, "balance.json")
TEMPLATE = open(os.path.join(OUT, "prompt.txt"), encoding="utf-8").read()

OPENERS = [
    "start with a short piece of context about the situation, then the ask",
    "start with a question word other than 'How' (What, Which, Where, Is, Can, Does ...)",
    "start with an imperative verb",
    "start with 'I need' or 'I want' or 'I'd like' style phrasing",
    "start with the thing or object the request is about",
    "start with a time or condition clause (When ..., After ..., If ..., Before ...)",
    "start with 'Is there a way' or 'Any way' style phrasing",
    "start with a statement of a problem the person has",
]


def read_key(name):
    with open(KEYS, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith(name + "="):
                v = line.split("=", 1)[1].strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                    v = v[1:-1]
                return v or None
    return None


def http():
    key = read_key("OPENROUTER_API_KEY")
    c = httpx.Client(timeout=httpx.Timeout(120.0, connect=20.0),
                     headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    del key
    return c


def slots():
    with open(BRIEFS, encoding="utf-8") as f:
        rows = [json.loads(l) for l in f]
    return [r for r in rows if r.get("author") == "author2"]


_titles = {}


def api_title(doc):
    if doc not in _titles:
        y = YAML(typ="safe")
        with open(os.path.join(GURU, doc), encoding="utf-8") as f:
            d = y.load(f)
        _titles[doc] = ((d.get("info") or {}).get("title") or "").strip()
    return _titles[doc]


def fmt_target(i, t, n):
    head = f"- target operation{'' if n == 1 else ' ' + str(i + 1)}:\n"
    params = "; ".join(
        f"{p.get('name')} ({p.get('in')}{', required' if p.get('required') else ''})"
        + (f": {p.get('description')}" if p.get("description") else "")
        for p in (t.get("parameters") or []))
    lines = [f"    method: {t.get('method')}", f"    path: {t.get('path')}",
             f"    operationId: {t.get('operationId')}", f"    summary: {t.get('summary') or ''}",
             f"    description: {(t.get('description') or '').strip()}",
             f"    parameters: {params or 'none'}"]
    if t.get("requestBody"):
        lines.append(f"    request body fields: {', '.join(t['requestBody'])}")
    return head + "\n".join(lines) + "\n"


def build_prompt(idx, s):
    ts = s["targets"]
    tb = "".join(fmt_target(i, t, len(ts)) for i, t in enumerate(ts))
    fb = ""
    if s["kind"] == "field" and s.get("field"):
        f = s["field"]
        fb = ("- field the query must ask about:\n"
              f"    name: {f.get('name')}\n    location: {f.get('location')}\n"
              f"    type: {f.get('type')}\n    allowed values: {f.get('enum')}\n"
              f"    description: {(f.get('description') or '').strip()}\n")
    brand = ("you may mention the API's brand or product name if it is natural." if idx % 2 == 0 else
             "do NOT mention the API's brand, vendor or product name.")
    p = TEMPLATE
    for k, v in {"{brand_rule}": brand, "{style}": s["style"], "{kind}": s["kind"],
                 "{api_title}": api_title(s["doc"]), "{opener_hint}": OPENERS[idx % len(OPENERS)],
                 "{targets_block}": tb, "{field_block}": fb}.items():
        p = p.replace(k, v)
    return p


def _sum(path):
    if not os.path.exists(path):
        return 0.0
    tot = 0.0
    for i, line in enumerate(open(path)):
        if i:
            tot += float(line.rstrip("\n").split("\t")[5] or 0)
    return tot


def spent():
    """This batch's spend."""
    return _sum(COSTS)


def spent_cumulative():
    """Both batches: the hard cap applies to this."""
    return _sum(COSTS) + _sum(PRIOR_COSTS)


def log_cost(sid, model, usage):
    new = not os.path.exists(COSTS)
    with open(COSTS, "a") as f:
        if new:
            f.write("slot_id\tmodel\tprompt_tokens\tcompletion_tokens\treasoning_tokens\tcost_usd\n")
        rt = ((usage.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0
        f.write(f"{sid}\t{model}\t{usage.get('prompt_tokens')}\t{usage.get('completion_tokens')}\t{rt}\t"
                f"{float(usage.get('cost') or 0):.8f}\n")


def parse(content):
    """Return (obj, how) or (None, reason). Accepts strict JSON, or JSON wrapped in a code fence."""
    if content is None:
        return None, "no content"
    c = content.strip()
    try:
        return json.loads(c), "strict"
    except ValueError:
        pass
    if c.startswith("```"):
        inner = c.split("\n", 1)[1] if "\n" in c else ""
        inner = inner.rsplit("```", 1)[0]
        try:
            return json.loads(inner.strip()), "fenced"
        except ValueError:
            pass
    return None, "invalid json"


def clean_query(q):
    q = q.strip()
    while len(q) >= 2 and q[0] == q[-1] and q[0] in "\"'":
        q = q[1:-1].strip()
    for a, b in (("“", "”"), ("‘", "’")):
        if q.startswith(a) and q.endswith(b):
            q = q[1:-1].strip()
    return q


def post(client, prompt):
    body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}],
            "temperature": TEMPERATURE, "top_p": TOP_P, "max_tokens": MAX_TOKENS,
            "provider": PROVIDER, "usage": {"include": True}}
    delay = 5.0
    for attempt in range(6):
        try:
            r = client.post("https://openrouter.ai/api/v1/chat/completions", json=body)
        except httpx.HTTPError as e:
            err = type(e).__name__
            time.sleep(delay); delay *= 2
            continue
        if r.status_code == 200:
            d = r.json()
            if "choices" in d:
                return d
            err = f"200 without choices: {str(d.get('error'))[:200]}"
        else:
            err = f"{r.status_code} {r.text[:300]}"
            if r.status_code not in (408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529):
                raise RuntimeError(err)
        time.sleep(delay); delay *= 2
    raise RuntimeError("transport retries exhausted: " + err)


def done_ids():
    if not os.path.exists(CALLS):
        return set()
    out = set()
    for l in open(CALLS):
        r = json.loads(l)
        if r.get("final"):
            out.add(r["id"])
    return out


def run(n):
    ss = slots()
    done = done_ids()
    client = http()
    k = 0
    for idx, s in enumerate(ss):
        if s["id"] in done:
            continue
        if k >= n:
            break
        if spent_cumulative() >= HARD_CAP:
            print("hard cap reached"); break
        prompt = build_prompt(idx, s)
        for attempt in (1, 2):
            d = post(client, prompt)
            msg = d["choices"][0].get("message") or {}
            content = msg.get("content")
            usage = d.get("usage") or {}
            log_cost(s["id"], d.get("model"), usage)
            obj, how = parse(content)
            q = clean_query(obj.get("query") or "") if isinstance(obj, dict) and isinstance(obj.get("query"), str) else ""
            ok = bool(q)
            final = ok or attempt == 2
            rec = {"id": s["id"], "slot_index": idx, "attempt": attempt, "requested_model": MODEL,
                   "resolved_model": d.get("model"), "provider": d.get("provider"),
                   "temperature": TEMPERATURE, "top_p": TOP_P, "finish_reason": d["choices"][0].get("finish_reason"),
                   "raw": content, "parse": how, "valid": ok,
                   "persona": obj.get("persona") if isinstance(obj, dict) else None,
                   "query": q, "usage": usage, "final": final,
                   "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
            with open(CALLS, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if ok:
                break
        k += 1
        print(s["id"], s["style"], s["kind"], "attempts", attempt, "|", q)
    client.close()
    print("spent so far", round(spent(), 6))


def credits(client):
    r = client.get("https://openrouter.ai/api/v1/credits")
    r.raise_for_status()
    return r.json()["data"]


def check():
    with httpx.Client(timeout=30) as c:
        models = c.get("https://openrouter.ai/api/v1/models").json()["data"]
    m = [x for x in models if x["id"] == MODEL]
    assert m, "model id not found"
    m = m[0]
    client = http()
    cr = credits(client)
    client.close()
    rec = {"before": {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **cr,
                      "remaining": cr["total_credits"] - cr["total_usage"]},
           "model": {"id": m["id"], "name": m.get("name"), "pricing": m.get("pricing"),
                     "hugging_face_id": m.get("hugging_face_id"),
                     "reasoning_supported": "reasoning" in (m.get("supported_parameters") or [])}}
    json.dump(rec, open(BALANCE, "w"), indent=2)
    print(json.dumps(rec["model"]), "remaining", round(rec["before"]["remaining"], 4))


def balance_after():
    rec = json.load(open(BALANCE))
    client = http()
    cr = credits(client)
    client.close()
    rec["after"] = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **cr, "remaining": cr["total_credits"] - cr["total_usage"]}
    rec["delta_usage"] = rec["after"]["total_usage"] - rec["before"]["total_usage"]
    rec["costs_tsv_sum"] = spent()
    json.dump(rec, open(BALANCE, "w"), indent=2)
    print({k: rec[k] for k in ("delta_usage", "costs_tsv_sum")}, "remaining", round(rec["after"]["remaining"], 4))


def assemble():
    final = {}
    for l in open(CALLS):
        r = json.loads(l)
        if r.get("final"):
            final[r["id"]] = r
    with open(os.path.join(OUT, "queries.jsonl"), "w") as fq, open(os.path.join(OUT, "query_meta.jsonl"), "w") as fm:
        for s in slots():
            r = final[s["id"]]
            if not r["query"]:
                # Both attempts failed the key check. If the final reply is valid JSON whose only
                # non-persona value is a string (the model misnamed the "query" key), take that
                # string unedited and flag it in notes.md; otherwise the slot stays empty.
                obj, _ = parse(r["raw"])
                vals = [v for k, v in (obj or {}).items() if k != "persona" and isinstance(v, str)]
                if isinstance(obj, dict) and len(vals) == 1:
                    r["query"] = clean_query(vals[0])
                    print("misnamed-key fallback:", s["id"])
            fq.write(json.dumps({"id": s["id"], "workload": s["workload"], "doc": s["doc"], "style": s["style"],
                                 "query": r["query"], "gold_ops": s["gold_ops"],
                                 "gold_pointer": s["gold_pointer"]}, ensure_ascii=False) + "\n")
            persona = r["persona"] if s["style"] == "human" else None
            fm.write(json.dumps({"id": s["id"], "kind": s["kind"], "persona": persona,
                                 "author": MODEL}, ensure_ascii=False) + "\n")
    print("wrote", len(final))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "check":
        check()
    elif cmd == "run":
        run(int(sys.argv[2]))
    elif cmd == "balance_after":
        balance_after()
    elif cmd == "assemble":
        assemble()
    elif cmd == "show":
        idx = int(sys.argv[2])
        print(build_prompt(idx, slots()[idx]))
