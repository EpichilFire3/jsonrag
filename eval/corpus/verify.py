# /// script
# requires-python = ">=3.11"
# dependencies = ["ruamel.yaml==0.19.1", "ruamel.yaml.clib==0.2.15", "jsonpointer==3.10"]
# ///
"""Check the built corpus and write data/VALIDATION.json. Exits non-zero on any failure.

Checks: data/ matches SHA256SUMS exactly (no missing, extra or changed files); every doc parses (YAML with
ruamel.yaml typ='safe', JSON with json) and is OpenAPI 3.x / Swagger 2.0 or a Postman v2.1 collection; every
query has the shared schema; every gold op exists in its doc; every gold pointer resolves (jsonpointer);
every w-guru and w-big query on a doc with more than 10 operations has exactly one gold_equiv.jsonl row, no other
query has one, and each row parallels its gold ops and lists only other ops of its doc;
auth_fixtures.json equals the fixtures recomputed by the documented rule; every w-guru doc has a licence record.
"""

import glob
import json
import os
import sys
from dataclasses import asdict, dataclass, fields

import jsonpointer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from corpuslib import (
    ANN,
    DATA,
    EQUIV_MIN_OPS,
    EQUIV_WORKLOADS,
    SUMS,
    UPSTREAM_GONE,
    WORKLOADS,
    GoldEquiv,
    Query,
    derive_gold_key,
    detect_spec_version,
    dump_json,
    hash_file,
    list_data_files,
    list_operations,
    load_doc,
    load_json,
    read_lines,
    resolve_auth,
    walk,
)

failures = []
report = {}


def fail(w, msg):
    failures.append(f"{w}: {msg}")


@dataclass(frozen=True)
class SumsReport:
    """data/ against SHA256SUMS; field order is the key order in VALIDATION.json."""

    listed: int
    present: int
    matched: int
    missing: list[str]
    extra: list[str]
    changed: list[str]


GONE_NOTE = " (its upstream is gone, so it cannot be downloaded again)"
SHOWN_OTHERS = 50


def describe_missing(path):
    """What to do about a listed file that is absent: nothing, when its upstream is deleted; build.py, when it
    copies the file from annotations/; else fetch.py and then build.py."""
    if path in UPSTREAM_GONE:
        return GONE_NOTE
    if os.path.exists(os.path.join(ANN, *path.split("/"))):
        return " (run build.py)"
    return " (run fetch.py, then build.py)"


def check_sums() -> SumsReport:
    expected = {}
    for line in read_lines(SUMS):
        h, p = line.rstrip("\n").split("  ", 1)
        expected[p] = h
    actual = set(list_data_files())
    matched, missing, changed = 0, [], []
    for p, h in expected.items():
        if p not in actual:
            missing.append(p)
        elif hash_file(os.path.join(DATA, p)) != h:
            changed.append(p)
        else:
            matched += 1
    extra = sorted(actual - set(expected))
    for k, paths in (("missing", missing), ("extra", extra), ("changed", changed)):
        for p in paths:
            fail("SHA256SUMS", f"{k}: {p}" + (describe_missing(p) if k == "missing" else ""))
    return SumsReport(
        listed=len(expected), present=len(actual), matched=matched, missing=missing, extra=extra, changed=changed
    )


def list_docs(w, wd):
    if w == "w-pm":
        return sorted(glob.glob(os.path.join(wd, "*.postman_collection.json")))
    if w == "w-soc":
        return sorted(glob.glob(os.path.join(wd, "socbenchd_*", "*", "*", "openapi.json")))
    skip = (
        "queries_upstream.json",
        "stats.json",
        "sample.json",
        "gold_corrections.json",
        "sources.json",
        "auth_fixtures.json",
        "licences.json",
    )
    return sorted(
        f
        for f in glob.glob(os.path.join(wd, "*"))
        if f.endswith((".yaml", ".json")) and not os.path.basename(f).endswith(skip)
    )


def check_equiv(w, wd, gold_of, ops_of, rep):
    ef = os.path.join(wd, "gold_equiv.jsonl")
    need = (
        {i for i, (doc, _) in gold_of.items() if len(ops_of[doc]) >= EQUIV_MIN_OPS} if w in EQUIV_WORKLOADS else set()
    )
    keys = [f.name for f in fields(GoldEquiv)]
    seen = set()
    for n, line in enumerate(read_lines(ef, encoding="utf-8") if os.path.exists(ef) else [], 1):
        e = json.loads(line)
        if list(e) != keys or e["id"] not in gold_of or e["id"] in seen:
            fail(w, f"gold_equiv line {n}: bad keys, unknown or repeated id")
            continue
        seen.add(e["id"])
        if e["id"] not in need:
            fail(
                w,
                f"{e['id']}: gold_equiv row for a query outside the equivalence rule (doc with at most 10 operations)",
            )
        doc, gold = gold_of[e["id"]]
        if len(e["equiv"]) != len(gold):
            fail(w, f"{e['id']}: gold_equiv has {len(e['equiv'])} lists for {len(gold)} gold ops")
            continue
        rep["equiv_rows"] += 1
        for g, alts in zip(gold, e["equiv"]):
            for op in alts:
                rep["equiv_ops"] += 1
                if not (isinstance(op, list) and len(op) == 2 and all(isinstance(x, str) for x in op)):
                    fail(w, f"{e['id']}: equivalent {op} is not a [METHOD, path] pair")
                elif tuple(op) not in ops_of[doc] or op == g:
                    fail(w, f"{e['id']}: equivalent {op} is not another op of {doc}")
    for i in sorted(need - seen):
        fail(w, f"{i}: no gold_equiv row, though its doc has more than 10 operations")


def report_absent(rel, sums):
    """True when data/<rel> is not there; a file the SHA256SUMS check has not named is named here."""
    if os.path.exists(os.path.join(DATA, rel)):
        return False
    if rel not in sums.missing:
        fail(rel.split("/")[0], f"missing: {rel}{describe_missing(rel)}")
    return True


def check_auth_fixtures(pm_docs, sums):
    if report_absent("w-pm/auth_fixtures.json", sums):
        return
    fx = load_json(os.path.join(DATA, "w-pm", "auth_fixtures.json"))
    n = 0
    for doc, rows in fx["collections"].items():
        if doc not in pm_docs:
            if f"w-pm/{doc}" not in UPSTREAM_GONE:
                fail("w-pm", f"auth_fixtures name {doc}, which is not in data/")
            continue
        c = pm_docs[doc]
        reqs = list(walk(c.get("item")))
        keys = [derive_gold_key(it, p) for it, p, _ in reqs]
        dup = {k for k in keys if keys.count(k) > 1}
        want = []
        for (it, p, chain), k in zip(reqs, keys):
            t, src = resolve_auth(it, chain, c)
            want.append({"request": k, "ambiguous_key": k in dup, "effective_auth": t, "from": src})
        if rows != want:
            fail("w-pm", f"auth_fixtures for {doc} differ from the rule")
        n += len(rows)
    report["w-pm"]["auth_fixture_collections"] = len(fx["collections"])
    report["w-pm"]["auth_fixture_requests"] = n


def check_licences(sums):
    if report_absent("w-guru/licences.json", sums):
        return
    lic = load_json(os.path.join(DATA, "w-guru", "licences.json"))
    guru_docs = {os.path.basename(f) for f in list_docs("w-guru", os.path.join(DATA, "w-guru"))}
    if set(lic) != guru_docs:
        fail("w-guru", f"licence records do not match docs: {sorted(set(lic) ^ guru_docs)}")
    report["w-guru"]["licence_records"] = len(lic)
    report["w-guru"]["licence_unverified"] = sorted(k for k, v in lic.items() if not v["verified"])


def list_shown(lines):
    """Every failure whose upstream is gone, then the first SHOWN_OTHERS of the rest and how many are left out.
    On a fresh clone every listed file is missing, and the three deleted ones come late in SHA256SUMS."""
    gone = [f for f in lines if GONE_NOTE in f]
    others = [f for f in lines if GONE_NOTE not in f]
    hidden = len(others) - SHOWN_OTHERS
    return gone + others[:SHOWN_OTHERS] + ([f"... and {hidden} more, all in VALIDATION.json"] if hidden > 0 else [])


def main():
    sums = check_sums()
    report["SHA256SUMS"] = asdict(sums)
    query_keys = [f.name for f in fields(Query)]
    pm_docs = {}
    for w in WORKLOADS:
        wd = os.path.join(DATA, w)
        rep = {
            "docs_parsed": 0,
            "docs_failed": 0,
            "operations": 0,
            "queries": 0,
            "by_style": {},
            "gold_ops_checked": 0,
            "gold_ops_missing": 0,
            "gold_pointers_checked": 0,
            "gold_pointers_unresolved": 0,
            "multi_op_queries": 0,
            "equiv_rows": 0,
            "equiv_ops": 0,
        }
        docs, ops_of, gold_of = {}, {}, {}
        for f in list_docs(w, wd):
            rel = os.path.relpath(f, wd)
            try:
                if w == "w-pm":
                    d = load_json(f, encoding="utf-8-sig")
                    schema = (d.get("info") or {}).get("schema") if isinstance(d, dict) else None
                    if "v2.1" not in (schema or ""):
                        raise ValueError("not a Postman v2.1 collection")
                else:
                    d = load_doc(f)
                    if not detect_spec_version(d):
                        raise ValueError("not OpenAPI 3.x / Swagger 2.0")
            except Exception as e:  # noqa: BLE001  any parse failure is recorded as a validation failure
                rep["docs_failed"] += 1
                fail(w, f"doc {rel} does not parse: {e}")
                continue
            if w == "w-pm":
                ops_of[rel] = {("REQUEST", derive_gold_key(it, p)) for it, p, _ in walk(d.get("item"))}
                pm_docs[rel] = d
            else:
                ops_of[rel] = set(list_operations(d))
            rep["operations"] += len(ops_of[rel])
            docs[rel] = d
            rep["docs_parsed"] += 1
        if w == "w-soc":
            for rel in list(ops_of):
                ops_of.setdefault(os.path.dirname(os.path.dirname(rel)), set()).update(ops_of[rel])
        qf = os.path.join(wd, "queries.jsonl")
        if os.path.exists(qf):
            ids = set()
            for n, line in enumerate(read_lines(qf, encoding="utf-8"), 1):
                q = json.loads(line)
                if list(q) != query_keys:
                    fail(w, f"line {n}: keys {list(q)}")
                    continue
                if q["workload"] != w or q["style"] not in ("llm", "human", "benchmark") or not q["query"].strip():
                    fail(w, f"{q['id']}: bad workload, style or query")
                if q["id"] in ids:
                    fail(w, f"duplicate id {q['id']}")
                ids.add(q["id"])
                rep["queries"] += 1
                rep["by_style"][q["style"]] = rep["by_style"].get(q["style"], 0) + 1
                rep["multi_op_queries"] += len(q["gold_ops"]) > 1
                if q["doc"] not in ops_of:
                    fail(w, f"{q['id']}: doc {q['doc']} not found")
                    continue
                gold_of[q["id"]] = (q["doc"], q["gold_ops"])
                if not q["gold_ops"]:
                    fail(w, f"{q['id']}: empty gold_ops")
                for op in q["gold_ops"]:
                    rep["gold_ops_checked"] += 1
                    if tuple(op) not in ops_of[q["doc"]]:
                        rep["gold_ops_missing"] += 1
                        fail(w, f"{q['id']}: gold op {op} not in {q['doc']}")
                if q["gold_pointer"] is not None:
                    rep["gold_pointers_checked"] += 1
                    try:
                        jsonpointer.resolve_pointer(docs[q["doc"]], q["gold_pointer"])
                    except jsonpointer.JsonPointerException as e:
                        rep["gold_pointers_unresolved"] += 1
                        fail(w, f"{q['id']}: pointer {q['gold_pointer']} unresolved: {e}")
        check_equiv(w, wd, gold_of, ops_of, rep)
        report[w] = rep

    check_auth_fixtures(pm_docs, sums)
    check_licences(sums)

    report["failures"] = failures
    dump_json(report, os.path.join(DATA, "VALIDATION.json"))
    print(
        f"SHA256SUMS: {sums.matched}/{sums.listed} matched, {len(sums.missing)} missing, "
        f"{len(sums.extra)} extra, {len(sums.changed)} changed"
    )
    for w in WORKLOADS:
        r = report[w]
        print(
            f"{w}: {r['docs_parsed']} docs ({r['docs_failed']} failed), {r['queries']} queries, "
            f"{r['gold_ops_checked']} gold ops ({r['gold_ops_missing']} missing), "
            f"{r['gold_pointers_checked']} pointers ({r['gold_pointers_unresolved']} unresolved)"
        )
    print(f"{len(failures)} failures" + ("" if not failures else ":\n  " + "\n  ".join(list_shown(failures))))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
