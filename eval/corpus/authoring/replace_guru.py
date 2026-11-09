"""Replace the 20 w-guru docs that failed the licence audit with openly licensed docs from the same quartiles.

Rule (recorded in the README):
  SEED2 = 20261109 * 10 + 2 = 202611092.
  Strata: the original rank-based operation-count quartiles of the original population (2626 docs).
  Candidates in quartile q: population docs not among the original 50, whose provider (x-providerName) is not one
  of azure.com, amazonaws.com, googleapis.com (already 13/8/6 of the kept 30), microsoft.com (same holder and
  source repo as Azure), github.com, stripe.com, kubernetes.io (already in w-big), and not a provider of a kept doc.
  Order: the quartile's candidates sorted by path, then random.Random(f"{SEED2}:Q{q}").shuffle.
  Walk the order; skip a provider already accepted in this replacement round; accept a doc if its licence verifies
  (open_licence below) until the quartile's quota is met (Q1 6, Q2 5, Q3 4, Q4 5).
  Licence verifies if info.license.name names MIT, Apache-2.0, BSD, ISC, CC-BY (no SA/NC/ND) or CC0; otherwise if an
  x-origin URL points to a GitHub repo whose LICENSE at the pinned HEAD commit is detected by GitHub as MIT,
  Apache-2.0, BSD-2/3-Clause, CC-BY-4.0 or CC0-1.0. Anything else (copyleft, proprietary, unknown) is rejected.
Query slots for new docs: sample_guru.make_slots (same seed formula f"{20261109}:{doc}"), ids guru-51..guru-70.
"""
import json
import os
import random
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sample_guru as sg  # noqa: E402
from lib import load_doc, operations  # noqa: E402

TOOLS = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.dirname(TOOLS)
GURU = os.path.join(CORPUS, ".src", "guru")
GURU_COMMIT = "f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49"
SEED2 = 20261109 * 10 + 2
QUOTA = {1: 6, 2: 5, 3: 4, 4: 5}
# azure.com/amazonaws.com/googleapis.com are already 13/8/6 of the kept 30; microsoft.com shares Azure's holder and
# source repo; github.com, stripe.com and kubernetes.io are already in w-big.
EXCLUDED_PROVIDERS = {"azure.com", "amazonaws.com", "googleapis.com", "microsoft.com", "github.com", "stripe.com",
                      "kubernetes.io"}
REMOVE = ["apisetu.gov.in__dhsekerala", "apisetu.gov.in__mpmsu", "apisetu.gov.in__transporthp",
          "apisetu.gov.in__transportjh", "apisetu.gov.in__ubseuk", "hubapi.com__analytics", "facecheck.id__",
          "fungenerators.com__barcode", "linuxfoundation.org__reimbursement", "sonar.trading__", "vonage.com__account",
          "climate.com__", "dweet.io__", "sportsdata.io__cfb-v3-scores", "winsms.co.za__", "funtranslations.com__",
          "mastodon.local__", "naviplancentral.com__", "sportsdata.io__nhl-v3-stats", "visualstudio.com__"]
OPEN_REPO_SPDX = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CC-BY-4.0", "CC0-1.0"}
_repo_cache = {}


def info_licence_ok(name):
    n = (name or "").lower()
    if not n or re.search(r"share-?alike|non-?commercial|no-?deriv|\bsa\b|\bnc\b|\bnd\b|gpl|mpl|mozilla|eupl", n):
        return None
    if re.search(r"\bmit\b", n):
        return "MIT"
    if "apache" in n:
        return "Apache-2.0"
    if re.search(r"\bbsd\b", n):
        return "BSD"
    if re.search(r"\bisc\b", n):
        return "ISC"
    if re.search(r"cc0", n):
        return "CC0-1.0"
    if re.search(r"creative commons attribution|cc[- ]by", n):
        return "CC-BY " + (re.search(r"\d\.\d", n).group(0) if re.search(r"\d\.\d", n) else "(version unstated)")
    return None


def gh(*args):
    return subprocess.run(["gh", "api", *args], capture_output=True, text=True, timeout=60)


def repo_licence(owner, repo):
    key = f"{owner}/{repo}"
    if key in _repo_cache:
        return _repo_cache[key]
    out = None
    r = gh(f"repos/{key}/license", "--jq", "[.license.spdx_id, .path] | @tsv")
    c = gh(f"repos/{key}/commits/HEAD", "--jq", ".sha")
    if r.returncode == 0 and c.returncode == 0:
        spdx, path = r.stdout.strip().split("\t")
        sha = c.stdout.strip()
        raw = f"https://raw.githubusercontent.com/{key}/{sha}/{path}"
        txt = subprocess.run(["curl", "-sSfL", raw], capture_output=True, text=True, timeout=60).stdout
        holder = next((ln.strip() for ln in txt.splitlines() if re.match(r"\s*copyright\s+(\(c\)|©|\d{4})", ln, re.I)), None)
        out = {"spdx": spdx, "commit": sha, "url": raw, "holder_line": holder}
    _repo_cache[key] = out
    return out


def origin_repos(urls):
    for u in urls or []:
        m = re.match(r"https?://(?:raw\.githubusercontent\.com|github\.com)/([^/]+)/([^/]+)/", u or "")
        if m:
            yield m.group(1), m.group(2), u


def licence_record(lic_rec, census_rec):
    """Return (record, verified?) for one doc."""
    path = lic_rec["path"]
    doc_url = f"https://raw.githubusercontent.com/APIs-guru/openapi-directory/{GURU_COMMIT}/{path}"
    holder = f"{lic_rec.get('provider')} (API provider, info.x-providerName; info.contact.name: {lic_rec.get('contact')!r})"
    name = (lic_rec.get("license") or {}).get("name")
    ok = info_licence_ok(name)
    if ok:
        return {"licence": ok, "licence_statement": f"info.license.name = {name!r}"
                + (f", url = {lic_rec['license'].get('url')}" if lic_rec["license"].get("url") else ""),
                "holder": holder, "holder_source": "info.x-providerName (the converted document carries no copyright line)",
                "statement_source": "info.license in the document", "statement_url": doc_url}, True
    for owner, repo, u in origin_repos(lic_rec.get("origin")):
        rl = repo_licence(owner, repo)
        if rl and rl["spdx"] in OPEN_REPO_SPDX:
            return {"licence": rl["spdx"], "licence_statement": f"LICENSE of {owner}/{repo} (x-origin {u})",
                    "holder": rl["holder_line"] or f"{owner} (repository owner; LICENSE has no copyright line)",
                    "holder_source": "copyright line of the LICENSE file" if rl["holder_line"] else "repository owner",
                    "statement_source": f"x-origin repository LICENSE at commit {rl['commit']}",
                    "statement_url": rl["url"]}, True
    return {"licence": None, "licence_statement": f"info.license.name = {name!r}; x-origin = {lic_rec.get('origin')}",
            "holder": holder, "statement_url": doc_url}, False


def main():
    census = {json.loads(x)["path"]: json.loads(x) for x in open(os.path.join(TOOLS, "guru_census.jsonl"))}
    lics = {json.loads(x)["path"]: json.loads(x) for x in open(os.path.join(TOOLS, "guru_licences.jsonl"))}
    sample = json.load(open(os.path.join(CORPUS, "w-guru", "sample.json")))
    removed = [d for d in sample["docs"] if any(d["doc"].startswith(p) for p in REMOVE)]
    kept = [d for d in sample["docs"] if d not in removed]
    assert len(removed) == 20 and len(kept) == 30, (len(removed), len(kept))
    assert [sum(d["quartile"] == q for d in removed) for q in (1, 2, 3, 4)] == [6, 5, 4, 5]

    # population and quartiles exactly as sample_guru.main
    pop, seen = [], set()
    for r in sorted(census.values(), key=lambda r: r["path"]):
        if not r["eligible"] or not r["operations"] or r.get("preferred") is False:
            continue
        key = (r.get("provider"), r.get("service"))
        if key in seen:
            continue
        seen.add(key)
        pop.append(r)
    pop.sort(key=lambda r: (r["operations"], r["path"]))
    n = len(pop)
    quart = [pop[i * n // 4:(i + 1) * n // 4] for i in range(4)]
    original = {d["source_path"] for d in sample["docs"]}
    kept_providers = {census[d["source_path"]]["provider"] for d in kept}

    records, walk_log, chosen, used = {}, [], [], set()
    for d in kept:
        rec, ok = licence_record(lics.get(d["source_path"]) or {"path": d["source_path"]}, census[d["source_path"]])
        records[d["doc"]] = {"doc": d["doc"], "source_path": d["source_path"], "status": "kept", "verified": ok, **rec}
    for q in (1, 2, 3, 4):
        cands = sorted((r for r in quart[q - 1] if r["path"] not in original
                        and r.get("provider") not in EXCLUDED_PROVIDERS and r.get("provider") not in kept_providers),
                       key=lambda r: r["path"])
        random.Random(f"{SEED2}:Q{q}").shuffle(cands)
        got = 0
        for r in cands:
            if got == QUOTA[q]:
                break
            if r.get("provider") in used or r["bytes"] >= 20_000_000:
                continue
            rec, ok = licence_record(lics[r["path"]], r)
            walk_log.append({"quartile": q, "path": r["path"], "accepted": ok, "licence": rec["licence"],
                             "why": rec["licence_statement"][:200]})
            if ok:
                used.add(r.get("provider"))
                chosen.append((q, r, rec))
                got += 1
        assert got == QUOTA[q], (q, got)

    new_docs, briefs = [], []
    for k, (q, r, rec) in enumerate(chosen, 51):
        name = r["path"][len("APIs/"):].replace("/", "__")
        doc = load_doc(os.path.join(GURU, r["path"]))
        ops = operations(doc)
        assert len(ops) == r["operations"]
        info = doc.get("info") or {}
        new_docs.append({"doc": name, "source_path": r["path"], "quartile": q, "operations": len(ops),
                         "version": r["version"], "title": info.get("title"), "bytes": r["bytes"], "doc_no": k})
        records[name] = {"doc": name, "source_path": r["path"], "status": "replacement", "verified": True, **rec}
        briefs.append({"doc": name, "title": info.get("title"),
                       "api_description": " ".join(str(info.get("description") or "").split())[:300],
                       "slots": sg.make_slots(doc, name, ops, k)})
    json.dump({"seed2": SEED2, "removed": [d["doc"] for d in removed], "new_docs": new_docs, "walk": walk_log},
              open(os.path.join(TOOLS, "guru_replacement.json"), "w"), indent=1)
    json.dump(records, open(os.path.join(TOOLS, "guru_licence_records.json"), "w"), indent=1)
    with open(os.path.join(TOOLS, "guru_briefs_new.jsonl"), "w") as f:
        for b in briefs:
            f.write(json.dumps(b, ensure_ascii=False, default=str) + "\n")
    for d in new_docs:
        print(d["quartile"], d["operations"], d["doc"], records[d["doc"]]["licence"])
    print("kept not verified:", [k for k, v in records.items() if not v["verified"]])


if __name__ == "__main__":
    main()
