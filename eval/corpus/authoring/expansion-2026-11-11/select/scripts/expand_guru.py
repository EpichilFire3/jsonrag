"""Draw 20 more w-guru documents with more than 20 operations (ticket #12, expansion 2026-11-11).

Same method as 8fe3b89:eval/corpus/authoring/replace_guru.py, extended. Reads downloaded documents as data only
(json / ruamel.yaml typ="safe"); run with `python -I`.

Rule (recorded in sample_addition.json):
  SEED3 = 202611113.
  Population: as the README's (2,626 docs at APIs-guru/openapi-directory f04b8d0b: parsed as OpenAPI 3.x / Swagger
  2.0, at least one operation, info.x-preferred not false, one doc per (x-providerName, x-serviceName), first by
  path). Candidates: population docs with more than 20 and at most 400 operations (the cap keeps per-query
  authoring feasible) and under 20 MB, that are not one of the 50 current w-guru docs or the 20 removed in the
  licence audit, whose provider is not azure.com, amazonaws.com, googleapis.com, microsoft.com, github.com,
  stripe.com or kubernetes.io, and not the provider of a current w-guru doc.
  Order: candidates sorted by path, then random.Random(f"{SEED3}:big20").shuffle.
  Walk the order; skip a provider already accepted in this draw; accept a doc when its licence verifies; stop at 20.
  Licence verifies if info.license.name names MIT, Apache-2.0, BSD, ISC, CC-BY (no SA/NC/ND) or CC0 (same regex as
  replace_guru.py); otherwise if an x-origin URL points to a GitHub repository whose LICENSE file at the pinned HEAD
  commit is MIT, Apache-2.0, BSD-2/3-Clause, CC-BY-4.0 or CC0-1.0. Copyleft, proprietary and unknown are rejected.
  Repository licence check (differs in mechanism from replace_guru.py, which asked the GitHub REST API for its
  detected SPDX id): HEAD commit from `git ls-remote https://github.com/<owner>/<repo> HEAD`; the first of
  LICENSE_NAMES present at that commit on raw.githubusercontent.com is read and classified by its canonical text
  (classify_licence); exactly one open family must match and no copyleft/restrictive marker may occur.

Usage: python -I expand_guru.py <guru_root> <guru_census.jsonl> <guru_licences.jsonl> <eval/corpus> <out_dir>
"""
import json
import os
import random
import re
import subprocess
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import load_doc, operations  # noqa: E402

GURU_COMMIT = "f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49"
GURU_REPO = "APIs-guru/openapi-directory"
SEED3 = 202611113
TARGET = 20
MIN_OPS_EXCLUSIVE = 20
MAX_OPS = 400
MAX_BYTES = 20_000_000
EXCLUDED_PROVIDERS = ["azure.com", "amazonaws.com", "googleapis.com", "microsoft.com", "github.com", "stripe.com",
                      "kubernetes.io"]
LICENSE_NAMES = ["LICENSE", "LICENSE.md", "LICENSE.txt", "LICENCE", "LICENCE.md", "LICENCE.txt", "LICENSE.rst",
                 "license", "license.md", "license.txt", "COPYING", "COPYING.md", "COPYING.txt"]
OPEN_REPO_SPDX = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CC-BY-4.0", "CC0-1.0"}
_repo_cache = {}


def info_licence_ok(name):
    """Verbatim from replace_guru.py."""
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


RESTRICTIVE = ["gnu general public", "gnu affero", "gnu lesser", "gnu library general", "mozilla public license",
               "european union public licence", "sharealike", "share-alike", "noncommercial",
               "non-commercial", "noderivatives", "no derivatives", "server side public license",
               "business source license", "advertising materials"]


def classify_licence(text):
    """Return (spdx or None, reason) from the canonical wording of a LICENSE file."""
    t = " ".join(text.split()).lower()
    bad = [k for k in RESTRICTIVE if k in t]
    if bad:
        return None, f"restrictive/copyleft wording: {bad}"
    fam = []
    if "apache license" in t and "version 2.0" in t:
        fam.append("Apache-2.0")
    if "permission is hereby granted, free of charge, to any person obtaining a copy" in t:
        fam.append("MIT")
    if "redistribution and use in source and binary forms" in t:
        fam.append("BSD-3-Clause" if ("neither the name" in t or "names of its contributors" in t) else "BSD-2-Clause")
    if "cc0 1.0 universal" in t:
        fam.append("CC0-1.0")
    if "attribution 4.0 international" in t:
        fam.append("CC-BY-4.0")
    if len(fam) == 1:
        return fam[0], "canonical text"
    return None, ("no recognised licence text" if not fam else f"several licence texts: {fam}")


def run(cmd, timeout=60):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)


def repo_licence(owner, repo):
    repo = re.sub(r"\.git$", "", repo)
    key = f"{owner}/{repo}"
    if key in _repo_cache:
        return _repo_cache[key]
    out = {"repo": key, "spdx": None}
    r = run(["git", "ls-remote", f"https://github.com/{key}", "HEAD"])
    if r.returncode != 0 or not r.stdout.strip():
        out["why"] = "repository not reachable on github.com (git ls-remote HEAD failed)"
    else:
        sha = r.stdout.split()[0]
        out["commit"] = sha
        for name in LICENSE_NAMES:
            raw = f"https://raw.githubusercontent.com/{key}/{sha}/{name}"
            c = run(["curl", "-sSfL", "--max-filesize", "1000000", "--proto", "=https", raw])
            if c.returncode == 0 and c.stdout.strip():
                spdx, why = classify_licence(c.stdout)
                holder = next((ln.strip() for ln in c.stdout.splitlines()
                               if re.match(r"\s*copyright\s+(\(c\)|©|\d{4})", ln, re.I)), None)
                out.update(spdx=spdx, url=raw, holder_line=holder, why=f"{name}: {why}")
                break
        else:
            out["why"] = f"no licence file at {sha} (tried {', '.join(LICENSE_NAMES)})"
    _repo_cache[key] = out
    return out


def origin_repos(urls):
    for u in urls or []:
        m = re.match(r"https?://(?:raw\.githubusercontent\.com|github\.com)/([^/]+)/([^/]+)/", u or "")
        if m:
            yield m.group(1), m.group(2), u


def licence_record(lic_rec):
    """Return (record, verified?, why) for one doc; record keys match annotations/w-guru/licences.json."""
    path = lic_rec["path"]
    doc_url = f"https://raw.githubusercontent.com/{GURU_REPO}/{GURU_COMMIT}/{path}"
    holder = f"{lic_rec.get('provider')} (API provider, info.x-providerName; info.contact.name: {lic_rec.get('contact')!r})"
    name = (lic_rec.get("license") or {}).get("name")
    ok = info_licence_ok(name)
    if ok:
        return {"licence": ok, "licence_statement": f"info.license.name = {name!r}"
                + (f", url = {lic_rec['license'].get('url')}" if lic_rec["license"].get("url") else ""),
                "holder": holder, "holder_source": "info.x-providerName (the converted document carries no copyright line)",
                "statement_source": "info.license in the document", "statement_url": doc_url}, True, None
    repo_notes = []
    for owner, repo, u in origin_repos(lic_rec.get("origin")):
        rl = repo_licence(owner, repo)
        repo_notes.append(f"{rl['repo']}: {rl.get('spdx')} ({rl.get('why')}{', commit ' + rl['commit'] if rl.get('commit') else ''})")
        if rl["spdx"] in OPEN_REPO_SPDX:
            return {"licence": rl["spdx"], "licence_statement": f"LICENSE of {rl['repo']} (x-origin {u})",
                    "holder": rl["holder_line"] or f"{owner} (repository owner; LICENSE has no copyright line)",
                    "holder_source": "copyright line of the LICENSE file" if rl["holder_line"] else "repository owner",
                    "statement_source": f"x-origin repository LICENSE at commit {rl['commit']}",
                    "statement_url": rl["url"]}, True, None
    why = f"info.license.name = {name!r}; x-origin = {lic_rec.get('origin')}"
    if repo_notes:
        why += "; repo licence: " + "; ".join(repo_notes)
    return {"licence": None, "licence_statement": why, "holder": holder, "statement_url": doc_url}, False, why


def doc_name(path):
    return path[len("APIs/"):].replace("/", "__")


def main():
    guru_root, census_p, lics_p, corpus, out_dir = sys.argv[1:6]
    census = {r["path"]: r for r in map(json.loads, open(census_p))}
    lics = {r["path"]: r for r in map(json.loads, open(lics_p))}
    sample = json.load(open(os.path.join(corpus, "annotations", "w-guru", "sample.json")))
    assert len(census) == 4138, len(census)
    assert sum(r["eligible"] for r in census.values()) == 4089

    # population and quartiles exactly as replace_guru.main / sample_guru.main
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
    assert n == sample["population"] == 2626, n
    quart = {r["path"]: i + 1 for i in range(4) for r in pop[i * n // 4:(i + 1) * n // 4]}
    strata = [{"quartile": q, "docs": sum(v == q for v in quart.values()),
               "min_ops": min(r["operations"] for r in pop if quart[r["path"]] == q),
               "max_ops": max(r["operations"] for r in pop if quart[r["path"]] == q)} for q in (1, 2, 3, 4)]
    assert strata == sample["strata"], strata

    by_name = {doc_name(p): p for p in census}
    current = [d["source_path"] for d in sample["docs"]]
    removed = [by_name[x] for x in sample["replacement"]["removed"]]
    assert len(current) == 50 and len(removed) == 20
    excluded_docs = set(current) | set(removed)
    current_providers = sorted({census[p]["provider"] for p in current})

    big = [r for r in pop if r["operations"] > MIN_OPS_EXCLUSIVE]
    not_excluded_doc = [r for r in big if r["path"] not in excluded_docs]
    not_fixed_prov = [r for r in not_excluded_doc if r.get("provider") not in EXCLUDED_PROVIDERS]
    not_cur_prov = [r for r in not_fixed_prov if r.get("provider") not in current_providers]
    cands = [r for r in not_cur_prov if r["operations"] <= MAX_OPS and r["bytes"] < MAX_BYTES]
    counts = {"population": n, "more_than_20_ops": len(big), "after_excluding_70_docs": len(not_excluded_doc),
              "after_excluding_fixed_providers": len(not_fixed_prov),
              "after_excluding_current_w_guru_providers": len(not_cur_prov),
              "candidates_after_400_op_cap": len(cands),
              "candidate_providers": len({r.get("provider") for r in cands})}
    print(counts)

    cands.sort(key=lambda r: r["path"])
    random.Random(f"{SEED3}:big20").shuffle(cands)

    walk, chosen, used, records = [], [], set(), {}
    for i, r in enumerate(cands):
        if len(chosen) == TARGET:
            break
        entry = {"order": i + 1, "path": r["path"], "provider": r.get("provider"), "operations": r["operations"]}
        if r.get("provider") in used:
            walk.append({**entry, "accepted": False, "licence": None,
                         "why": "provider already accepted in this draw"})
            continue
        rec, ok, why = licence_record(lics[r["path"]])
        walk.append({**entry, "accepted": ok, "licence": rec["licence"],
                     "why": (rec["licence_statement"] if ok else "licence not verified: " + why)[:400]})
        print(i + 1, ok, r["operations"], r["path"], rec["licence"], flush=True)
        if ok:
            used.add(r.get("provider"))
            chosen.append((r, rec))
    assert len(chosen) == TARGET, len(chosen)

    new_docs, lic_out = [], {}
    for k, (r, rec) in enumerate(chosen, 71):
        name = doc_name(r["path"])
        doc = load_doc(os.path.join(guru_root, r["path"]))
        ops = operations(doc)
        assert len(ops) == r["operations"]
        new_docs.append({"doc": name, "source_path": r["path"], "quartile": quart[r["path"]],
                         "operations": len(ops), "version": r["version"], "title": (doc.get("info") or {}).get("title"),
                         "bytes": r["bytes"], "doc_no": k, "status": "expansion 2026-11-11"})
        lic_out[name] = {"doc": name, "source_path": r["path"], "status": "expansion", "verified": True, **rec}

    rule = (
        f"seed3 = {SEED3}. Population: the README's 2,626 docs (APIs-guru/openapi-directory {GURU_COMMIT}; parsed; "
        "at least one operation; info.x-preferred not false; one doc per (x-providerName, x-serviceName)). "
        f"Candidates: population docs with more than {MIN_OPS_EXCLUSIVE} and at most {MAX_OPS} operations (the cap "
        "keeps per-query authoring feasible; applied when forming the candidate list, before the shuffle) and under "
        "20 MB, not among the 50 current w-guru docs or the 20 removed in the 2026-11-09 licence audit, whose "
        f"provider is not {', '.join(EXCLUDED_PROVIDERS)}, and not the provider of a current w-guru doc. "
        f"Order: candidates sorted by path, then random.Random(f\"{{seed3}}:big20\").shuffle. Walk the order; skip "
        "a provider already accepted in this draw; accept a doc when its licence verifies; stop at 20. A licence "
        "verifies if info.license.name names MIT, Apache-2.0, BSD, ISC, CC-BY (not SA/NC/ND) or CC0, or else an "
        "x-origin URL points to a GitHub repository whose LICENSE at a pinned HEAD commit is MIT, Apache-2.0, "
        "BSD-2/3-Clause, CC-BY-4.0 or CC0-1.0; copyleft (GPL, AGPL, LGPL, MPL, EUPL), proprietary and unknown "
        "licences are rejected. Repository licences were classified from the LICENSE text read at the HEAD commit "
        "given by git ls-remote (raw.githubusercontent.com), not from the GitHub REST API's detected SPDX id. "
        "New docs are numbered doc_no 71-90 in acceptance order. Scripts: .research/json-rag/query-growth/select/"
        "scripts (guru_census.py, lic_census.py, expand_guru.py, lock_entries.py).")
    addition = {"expansion_2026_11_11": {
        "seed3": SEED3,
        "reason": "ticket #12: P1's decision rule uses only queries on docs with more than 10 operations; only 20 of "
                  "the 50 w-guru docs qualify, and queries cluster within docs, so more docs buy more power",
        "population": counts,
        "min_operations_exclusive": MIN_OPS_EXCLUSIVE,
        "max_operations_cap": MAX_OPS,
        "excluded_docs": {"current_w_guru": sorted(doc_name(p) for p in current),
                          "removed_in_licence_audit": sample["replacement"]["removed"]},
        "excluded_providers": {"fixed": EXCLUDED_PROVIDERS, "current_w_guru": current_providers},
        "rule": rule,
        "examined": len(walk),
        "rejected": sum(not w["accepted"] for w in walk),
        "docs": new_docs,
        "walk": walk,
    }}
    json.dump(addition, open(os.path.join(out_dir, "sample_addition.json"), "w"), indent=1, ensure_ascii=False)
    json.dump(lic_out, open(os.path.join(out_dir, "licences.json"), "w"), indent=1, ensure_ascii=False)
    with open(os.path.join(out_dir, "docs.txt"), "w") as f:
        for d in new_docs:
            f.write(f"{d['doc']}\t{d['operations']}\n")
    print("examined", len(walk), "rejected", sum(not w["accepted"] for w in walk))
    for d in new_docs:
        print(d["doc_no"], d["operations"], d["doc"], lic_out[d["doc"]]["licence"])


if __name__ == "__main__":
    main()
