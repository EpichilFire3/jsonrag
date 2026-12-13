# /// script
# requires-python = ">=3.11"
# dependencies = ["ruamel.yaml==0.19.1", "ruamel.yaml.clib==0.2.15"]
# ///
"""Lay out data/ deterministically from data/.cache (filled by fetch.py) plus annotations/.

Steps: copy every lock entry to data/<target>; copy annotations/<workload>/* to data/<workload>/; derive
w-rest/queries.jsonl, w-soc/{queries.jsonl,gold_ops_resolved.jsonl,stats.json}, w-big/stats.json and
w-pm/sources.json from the fetched files. Built files are made read-only. --write-sums rewrites SHA256SUMS
(maintainers only, after an intended change).
"""

import glob
import json
import os
import shutil
import stat
import sys
from dataclasses import asdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from corpuslib import (
    ANN,
    CACHE,
    DATA,
    LOCK,
    SUMS,
    UPSTREAM_GONE,
    WORKLOADS,
    LockEntry,
    Query,
    count_cyclic_schemas,
    derive_gold_key,
    detect_spec_version,
    dump_json,
    find_schemas,
    hash_file,
    list_data_files,
    list_operations,
    load_doc,
    load_json,
    measure_collection,
    walk,
    write_jsonl,
)


def build_rest():
    out = os.path.join(DATA, "w-rest")
    typo = {}
    for c in load_json(os.path.join(out, "gold_corrections.json")):
        if "kind" not in c:
            typo[(c["id"].split("-")[1], " ".join(c["upstream"].split()))] = c["corrected"]
    rows = []
    for api in ("spotify", "tmdb"):
        ops = set(list_operations(load_doc(os.path.join(out, f"{api}_oas.json"))))
        qs = load_json(os.path.join(out, f"{api}_queries_upstream.json"), encoding="utf-8")
        for i, q in enumerate(qs, 1):
            gold = []
            for s in q["solution"]:
                s2 = " ".join(s.split())
                s2 = typo.get((api, s2), s2)
                m, p = s2.split(" ", 1)
                if (m, p) not in ops:
                    sys.exit(f"w-rest: {api} query {i}: {s2} not in spec and no correction recorded")
                if [m, p] not in gold:
                    gold.append([m, p])
            rows.append(
                Query(
                    id=f"rest-{api}-{i:03d}",
                    workload="w-rest",
                    doc=f"{api}_oas.json",
                    style="benchmark",
                    query=q["query"].strip(),
                    gold_ops=gold,
                    gold_pointer=None,
                )
            )
    write_jsonl(os.path.join(out, "queries.jsonl"), rows)


def build_soc():
    out = os.path.join(DATA, "w-soc")
    rows, resolved = [], []
    stats = {
        "domains": 0,
        "services": 0,
        "operations": 0,
        "queries": 0,
        "ambiguous_gold_ops": 0,
        "missing_gold_ops": [],
    }
    for qf in sorted(glob.glob(os.path.join(out, "socbenchd_*", "*", "queries.json"))):
        dom_dir = os.path.relpath(os.path.dirname(qf), out)
        stats["domains"] += 1
        by_op = {}
        for spec in sorted(glob.glob(os.path.join(os.path.dirname(qf), "*", "openapi.json"))):
            stats["services"] += 1
            ops = list_operations(load_doc(spec))
            stats["operations"] += len(ops)
            for op in ops:
                by_op.setdefault(op, []).append(os.path.relpath(spec, out))
        run, dom = dom_dir.split("/")
        for i, q in enumerate(load_json(qf, encoding="utf-8")["queries"], 1):
            qid = f"soc-{run.split('_')[1]}-{dom.split('-')[0]}-{i:02d}"
            gold, res = [], []
            for e in q["endpoints"]:
                m, p = " ".join(e.split()).split(" ", 1)
                if (m, p) not in by_op:
                    stats["missing_gold_ops"].append([qid, e])
                if len(by_op.get((m, p), [])) > 1:
                    stats["ambiguous_gold_ops"] += 1
                if [m, p] not in gold:
                    gold.append([m, p])
                    res.append({"op": [m, p], "service_files": by_op.get((m, p), [])})
            rows.append(
                Query(
                    id=qid,
                    workload="w-soc",
                    doc=dom_dir,
                    style="benchmark",
                    query=q["query"].strip(),
                    gold_ops=gold,
                    gold_pointer=None,
                )
            )
            resolved.append({"id": qid, "gold": res})
            stats["queries"] += 1
    write_jsonl(os.path.join(out, "queries.jsonl"), rows)
    with open(os.path.join(out, "gold_ops_resolved.jsonl"), "w") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in resolved)
    dump_json(stats, os.path.join(out, "stats.json"))


def build_big(lock: list[LockEntry]):
    stats = {}
    for e in (e for e in lock if e.workload == "w-big"):
        name = os.path.basename(e.target)
        path = os.path.join(DATA, e.target)
        doc = load_doc(path)
        repo = e.repo.split("github.com/")[1]
        stats[name] = {
            "source": e.repo,
            "commit": e.commit,
            "commit_date": e.commit_date,
            "path": e.path,
            "licence": e.licence,
            "raw_url": f"https://raw.githubusercontent.com/{repo}/{e.commit}/{e.path}",
            "spec_version": detect_spec_version(doc),
            "paths": len(doc.get("paths") or {}),
            "operations": len(list_operations(doc)),
            "component_schemas": len(find_schemas(doc)[0]),
            "schemas_on_ref_cycles": count_cyclic_schemas(doc),
            "bytes": os.path.getsize(path),
        }
    dump_json(stats, os.path.join(DATA, "w-big", "stats.json"))


def build_pm(lock: list[LockEntry]):
    sources = []
    for e in (e for e in lock if e.workload == "w-pm"):
        c = load_json(os.path.join(DATA, e.target), encoding="utf-8-sig")
        keys = [derive_gold_key(it, path) for it, path, _ in walk(c.get("item"))]
        dup = {k for k in keys if keys.count(k) > 1}
        repo = e.repo.split("github.com/")[1]
        sources.append(
            {
                "doc": os.path.basename(e.target),
                "repo": e.repo,
                "commit": e.commit,
                "commit_date": e.commit_date,
                "path": e.path,
                "licence": e.licence,
                "raw_url": f"https://raw.githubusercontent.com/{repo}/{e.commit}/{e.path.replace(' ', '%20')}",
                "collection_name": c["info"].get("name"),
                "schema": c["info"].get("schema"),
                "ambiguous_keys": len(dup),
                **asdict(measure_collection(c)),
            }
        )
    dump_json(sources, os.path.join(DATA, "w-pm", "sources.json"))


def main():
    lock = [LockEntry(**e) for e in load_json(LOCK, encoding="utf-8")["entries"]]
    missing = [e.target for e in lock if not os.path.exists(os.path.join(CACHE, e.sha256))]
    gone = [t for t in missing if t in UPSTREAM_GONE]
    refetchable = [t for t in missing if t not in UPSTREAM_GONE]
    if gone:
        print(
            f"{len(gone)} cache files missing, and their upstream is gone (the repository was deleted, checked "
            f"2026-12-13), so fetch.py cannot restore them: {gone}",
            file=sys.stderr,
        )
    if refetchable:
        print(f"{len(refetchable)} cache files missing (run fetch.py first), e.g. {refetchable[:3]}", file=sys.stderr)
    if missing:
        sys.exit(1)
    for w in WORKLOADS:
        shutil.rmtree(os.path.join(DATA, w), ignore_errors=True)
    for e in lock:
        src = os.path.join(CACHE, e.sha256)
        if hash_file(src) != e.sha256:
            sys.exit(f"cache file for {e.target} does not match its sha256; re-run fetch.py")
        dest = os.path.join(DATA, e.target)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(src, dest)
    for w in WORKLOADS:
        a = os.path.join(ANN, w)
        if os.path.isdir(a):
            for f in sorted(os.listdir(a)):
                shutil.copyfile(os.path.join(a, f), os.path.join(DATA, w, f))
    build_rest()
    build_soc()
    build_big(lock)
    build_pm(lock)
    files = list_data_files()
    for f in files:
        p = os.path.join(DATA, f)
        os.chmod(p, os.stat(p).st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    if "--write-sums" in sys.argv:
        with open(SUMS, "w") as fo:
            for f in files:
                fo.write(f"{hash_file(os.path.join(DATA, f))}  {f}\n")
        print("SHA256SUMS rewritten")
    print(f"built {len(files)} data files in {DATA}")


if __name__ == "__main__":
    main()
