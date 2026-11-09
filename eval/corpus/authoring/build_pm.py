"""Copy the 20 selected Postman collections into w-pm/, record sources and features, compute auth
fixtures, and draw seeded query targets (briefs for authoring).

Gold key for a request: its item "id" if present, else its folder path and name joined by "/", each
segment escaped RFC 6901 style ("~" -> "~0", "/" -> "~1") so names that contain "/" stay unambiguous.
"""
import json
import os
import random
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import CORPUS, ptr_escape  # noqa: E402
from pm_lib import effective_auth, features, walk  # noqa: E402

SEED = 20261109
TOOLS = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(CORPUS, ".src", "pm")
OUT = os.path.join(CORPUS, "w-pm")
LICENCES = {"Adyen/adyen-postman": "MIT", "Brightspace/Postman-Collections": "Apache-2.0",
            "Krusty84/Teamcenter_REST_API": "MIT", "Road511/road511-examples": "MIT",
            "SAP-samples/byd-api-samples": "Apache-2.0", "andifalk/api-security": "Apache-2.0",
            "aweber/public-api-examples": "BSD-3-Clause", "binance/binance-api-postman": "MIT",
            "decodableco/examples": "Apache-2.0", "oracle/hospitality-api-docs": "UPL-1.0",
            "privateai/deid-examples": "MIT", "smartgic/ovos-api": "MIT", "stripe/stripe-postman": "MIT",
            "thomasdarimont/keycloak-project-example": "Apache-2.0", "xdevplatform/postman-twitter-api": "Apache-2.0"}
AUTH_RULE_SOURCES = [
    "https://learning.postman.com/docs/sending-requests/authorization/specifying-authorization-details/ "
    "(sections 'Inherit authorization', 'Inherit auth in a request', 'Inherit auth in a folder')",
    "postmanlabs/postman-collection@42072b6c56ea9dc1c13406e974673151e8daa0b5 lib/collection/item.js "
    "Item#getAuth: request auth if present, else findInParents('auth') (nearest ancestor first)",
]


def gold_key(it, path):
    if it.get("id"):
        return it["id"]
    return "/".join(ptr_escape(s) for s in list(path) + [it.get("name", "")])


def req_brief(it, path):
    r = it.get("request")
    if isinstance(r, str):
        method, url, desc, body = "GET", r, "", None
    else:
        method = r.get("method", "GET")
        u = r.get("url")
        url = u.get("raw") if isinstance(u, dict) else u
        d = r.get("description")
        desc = d.get("content") if isinstance(d, dict) else d
        b = r.get("body") or {}
        body = (b.get("raw") or "")[:300] if b.get("mode") == "raw" else (
            [p.get("key") for p in (b.get(b.get("mode")) or []) if isinstance(p, dict)][:12] if b.get("mode") in ("urlencoded", "formdata") else None)
    return {"name": it.get("name"), "folder": list(path), "method": method, "url": str(url)[:250],
            "description": " ".join(str(desc or "").split())[:400], "body": body}


def safe_name(repo, path):
    base = os.path.basename(path).replace(".postman_collection", "").replace(".json", "")
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-")
    return f"{repo.split('/')[0]}__{base}.postman_collection.json"


def main():
    selected = json.load(open(os.path.join(SRC, "selected.json")))
    dates = {}
    for line in open(os.path.join(SRC, "commit_dates.txt")):
        repo, sha, date = line.split()
        dates[sha] = date
    sources, fixtures, briefs = [], {}, []
    for n, s in enumerate(selected, 1):
        name = safe_name(s["repo"], s["path"])
        shutil.copyfile(os.path.join(SRC, os.path.basename(s["file"])), os.path.join(OUT, name))
        c = json.load(open(os.path.join(OUT, name), encoding="utf-8-sig"))
        ft = features(c)
        reqs = list(walk(c.get("item")))
        keys = [gold_key(it, path) for it, path, _ in reqs]
        dup = {k for k in keys if keys.count(k) > 1}
        auth = []
        for (it, path, chain), k in zip(reqs, keys):
            t, src = effective_auth(it, chain, c)
            auth.append({"request": k, "ambiguous_key": k in dup, "effective_auth": t, "from": src})
        fixtures[name] = auth
        sources.append({"doc": name, "repo": f"https://github.com/{s['repo']}", "commit": s["sha"],
                        "commit_date": dates[s["sha"]], "path": s["path"], "licence": LICENCES[s["repo"]],
                        "raw_url": f"https://raw.githubusercontent.com/{s['repo']}/{s['sha']}/{s['path'].replace(' ', '%20')}",
                        "collection_name": c["info"].get("name"), "schema": c["info"].get("schema"),
                        "ambiguous_keys": len(dup), **ft})
        pool = [(it, path) for (it, path, _), k in zip(reqs, keys) if k not in dup]
        r = random.Random(f"{SEED}:pm:{name}")
        styles = ["llm"] * 5 + ["human"] * 5
        r.shuffle(styles)
        two_slot = r.randrange(10) if len(pool) >= 2 else None
        targets = r.sample(pool, 10) if len(pool) >= 10 else [r.choice(pool) for _ in range(10)]
        slots = []
        for i in range(10):
            it, path = targets[i]
            tg = [{"key": gold_key(it, path), **req_brief(it, path)}]
            kind = "op"
            if i == two_slot:
                same = [p for p in pool if p[1] == path and p[0] is not it] or [p for p in pool if p[0] is not it]
                it2, path2 = r.choice(same)
                tg.append({"key": gold_key(it2, path2), **req_brief(it2, path2)})
                kind = "two-op"
            slots.append({"id": f"pm-{n:02d}-{i + 1:02d}", "doc": name, "style": styles[i], "kind": kind, "targets": tg})
        d = c["info"].get("description")
        briefs.append({"doc": name, "title": c["info"].get("name"),
                       "description": " ".join(str(d.get("content") if isinstance(d, dict) else d or "").split())[:300],
                       "slots": slots})
    json.dump(sources, open(os.path.join(OUT, "sources.json"), "w"), indent=1)
    json.dump({"rule": "request auth if set and not 'inherit'; else nearest ancestor folder auth that is set and "
                       "not 'inherit'; else collection auth; else 'noauth'. An auth of type 'noauth' is a set value, "
                       "so it stops inheritance. A missing auth object means inherit (v2.1 exports omit it).",
               "rule_sources": AUTH_RULE_SOURCES, "key_format": "item id if present, else folder path + name joined by '/', "
               "segments escaped ~ -> ~0, / -> ~1",
               "collections": fixtures}, open(os.path.join(OUT, "auth_fixtures.json"), "w"), indent=1)
    with open(os.path.join(TOOLS, "pm_briefs.jsonl"), "w") as f:
        for b in briefs:
            f.write(json.dumps(b, ensure_ascii=False) + "\n")
    for s in sources:
        print(s["requests"], s["depth"], s["coll_vars"], s["coll_auth"], s["folder_auth"], s["req_noauth"], s["ambiguous_keys"], s["doc"])


if __name__ == "__main__":
    main()
