"""One-off: write eval/corpus/sources.lock.json from the raw downloads of the original working corpus.

Kept for the record; fetch.py re-downloads every entry and checks the sha256 recorded here.
Usage: python -I make_lock.py <.experiment/_corpus> <repo_licences.tsv> <eval/corpus>
"""
import glob
import hashlib
import json
import os
import sys
import urllib.parse

OLD, LIC_TSV, OUT = sys.argv[1:4]
SRC = os.path.join(OLD, ".src")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def raw(repo, commit, path):
    return f"https://raw.githubusercontent.com/{repo}/{commit}/{urllib.parse.quote(path)}"


repo_lic = {}
for line in open(LIC_TSV, encoding="utf-8"):
    repo, commit, spdx, url, holder, _ = (line.rstrip("\n").split("\t") + [""] * 6)[:6]
    owner = repo.split("/")[0]
    repo_lic[repo] = {"spdx": spdx, "licence_url": url,
                      "holder": holder or f"{owner} (repository owner; LICENSE has no copyright line)"}
repo_lic["kubernetes/kubernetes"]["holder"] = "The Kubernetes Authors (per source headers; LICENSE has no copyright line)"
repo_lic["smartgic/ovos-api"]["spdx"] = "MIT text, labelled Apache-2.0"

entries = []


def add(workload, target, repo, commit, path, local, licence, holder, licence_url, commit_date=None, used_by=None,
        fetch_only=False, note=None):
    e = {"workload": workload, "target": target, "raw_url": raw(repo, commit, path), "repo": f"https://github.com/{repo}",
         "commit": commit, "path": path, "licence": licence, "holder": holder, "licence_source": licence_url,
         "sha256": sha(local), "bytes": os.path.getsize(local), "transform": "copy"}
    if commit_date:
        e["commit_date"] = commit_date
    if used_by:
        e["inputs_to"] = used_by
    if fetch_only:
        e["fetch_only"] = True
    if note:
        e["note"] = note
    entries.append(e)


# w-rest
R, RC = "Yifan-Song793/RestGPT", "d99012860cb45323975bf5780152d7aa44f390f5"
rl = repo_lic[R]
add("w-rest", "w-rest/spotify_oas.json", R, RC, "specs/spotify_oas.json", f"{SRC}/restgpt/spotify_oas.json",
    "Spotify Developer Terms (proprietary; not covered by the RestGPT MIT licence)", "Spotify AB",
    "https://developer.spotify.com/terms", fetch_only=True,
    note="Spotify Web API description owned by Spotify; fetch only, never redistribute, never send to hosted free-tier LLMs")
add("w-rest", "w-rest/tmdb_oas.json", R, RC, "specs/tmdb_oas.json", f"{SRC}/restgpt/tmdb_oas.json",
    "TMDB API Terms of Use (non-commercial; not covered by the RestGPT MIT licence)", "TMDB (The Movie Database)",
    "https://www.themoviedb.org/api-terms-of-use", fetch_only=True,
    note="This product uses the TMDB API but is not endorsed or certified by TMDB. Fetch only, never redistribute, "
         "never send to hosted free-tier LLMs")
for api in ("spotify", "tmdb"):
    add("w-rest", f"w-rest/{api}_queries_upstream.json", R, RC, f"datasets/{api}.json", f"{SRC}/restgpt/{api}.json",
        rl["spdx"], rl["holder"], rl["licence_url"], used_by=["w-rest/queries.jsonl"])

# w-soc
S, SC = "IAAS/SOCBench", "88ad5a947d151f56976c215ebd4707094909f14b"
sl = repo_lic[S]
base = f"{SRC}/soc/socbench-d/benchmark"
for f in sorted(glob.glob(f"{base}/socbenchd_*/*/queries.json") + glob.glob(f"{base}/socbenchd_*/*/*/openapi.json")):
    rel = os.path.relpath(f, base)
    add("w-soc", f"w-soc/{rel}", S, SC, f"socbench-d/benchmark/{rel}", f, sl["spdx"], sl["holder"], sl["licence_url"],
        commit_date="2025-12-01T20:50:51Z",
        used_by=["w-soc/queries.jsonl", "w-soc/gold_ops_resolved.jsonl", "w-soc/stats.json"])

# w-big
big = json.load(open(os.path.join(OLD, "w-big", "stats.json")))
for name, s in big.items():
    repo = s["source"].split("github.com/")[1]
    lr = repo_lic[repo]
    add("w-big", f"w-big/{name}", repo, s["commit"], s["path"], f"{SRC}/big/{name}", lr["spdx"], lr["holder"],
        lr["licence_url"], commit_date=s["commit_date"], used_by=["w-big/stats.json"])

# w-guru
G, GC = "APIs-guru/openapi-directory", "f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49"  # gitleaks:allow (git commit SHA, not a secret)
lic = json.load(open(os.path.join(OUT, "annotations", "w-guru", "licences.json")))
for name, r in lic.items():
    add("w-guru", f"w-guru/{name}", G, GC, r["source_path"], f"{SRC}/guru/{r['source_path']}",
        r["licence"] or "UNVERIFIED: " + r["licence_statement"], r["holder"], r["statement_url"],
        note=None if r["verified"] else "licence not verified as open (see annotations/w-guru/licences.json)")

# w-pm
srcs = json.load(open(os.path.join(OLD, "w-pm", "sources.json")))
sel = {s["path"]: s for s in json.load(open(f"{SRC}/pm/selected.json"))}
for s in srcs:
    repo = s["repo"].split("github.com/")[1]
    lr = repo_lic[repo]
    note = None
    if repo == "xdevplatform/postman-twitter-api":
        note = "contains real tweets in examples; never send to hosted free-tier LLMs"
    add("w-pm", f"w-pm/{s['doc']}", repo, s["commit"], s["path"], f"{SRC}/pm/{os.path.basename(sel[s['path']]['file'])}",
        lr["spdx"], lr["holder"], lr["licence_url"], commit_date=s["commit_date"], used_by=["w-pm/sources.json"], note=note)

json.dump({"description": "One entry per fetched file. fetch.py downloads raw_url into data/.cache/<sha256> and fails on "
                          "any sha256 mismatch; build.py copies it to data/<target> (transform 'copy').",
           "entries": entries}, open(os.path.join(OUT, "sources.lock.json"), "w"), indent=1)
print(len(entries), "entries")
