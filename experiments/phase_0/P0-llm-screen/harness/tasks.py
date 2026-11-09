"""Select the 40 request-construction tasks (card, 'Held fixed').

Population: W-GURU llm-style queries with exactly one gold operation whose operation (path-level parameters
copied in) has at least one required parameter other than a path parameter, or a request body (OAS3
requestBody; Swagger 2.0 a body or formData parameter). This reading reproduces the card's 172 exactly (see
notes.md ruling); counting path parameters as well gives 215. Restricted to tasks whose stub-pretty render is at most 6,000 o200k_base tokens. 40 drawn
with random.Random(SEED).sample over the eligible ids sorted. Writes harness/tasks.json (ids and gold ops only,
no corpus content) and prints the population counts.

Usage: python harness/tasks.py [--write]
"""
import json
import os
import random
import statistics
import sys

from common import SEED, SUB, deref_shallow, is_swagger2, load_doc, ntok, operation_unit, queries
from render import RENDERS, TooLarge, render

LIMIT = 6000
N = 40


def needs_input(doc, unit):
    params = [deref_shallow(doc, p) for p in unit.get("parameters") or []]
    if any(isinstance(p, dict) and p.get("required") and p.get("in") != "path" for p in params):
        return True
    if is_swagger2(doc):
        return any(isinstance(p, dict) and p.get("in") in ("body", "formData") for p in params)
    return "requestBody" in unit


def main():
    qs = [q for q in queries() if q["style"] == "llm" and len(q["gold_ops"]) == 1]
    pop, sizes, elig = [], {}, []
    for q in qs:
        doc = load_doc(q["doc"])
        m, p = q["gold_ops"][0]
        unit = operation_unit(doc, m, p)
        if not needs_input(doc, unit):
            continue
        pop.append(q)
        toks = {}
        for r in RENDERS:
            try:
                toks[r] = ntok(render(doc, unit, r))
            except TooLarge:
                toks[r] = 10**9
        sizes[q["id"]] = toks
        if toks["stub-pretty"] <= LIMIT:
            elig.append(q)
    print(f"single-op llm queries: {len(qs)}; with required params or body: {len(pop)}; "
          f"stub-pretty <= {LIMIT}: {len(elig)}")
    for r in RENDERS:
        allv = [sizes[q['id']][r] for q in pop if sizes[q['id']][r] < 10**9]
        ev = [sizes[q['id']][r] for q in elig]
        print(f"  {r:18s} population mean {statistics.mean(allv):8.0f} (n={len(allv)})  eligible mean "
              f"{statistics.mean(ev):7.0f} max {max(ev)}")
    ids = sorted(q["id"] for q in elig)
    draw = sorted(random.Random(SEED).sample(ids, N))
    byid = {q["id"]: q for q in elig}
    out = {"seed": SEED, "rule": __doc__.strip().splitlines()[2:7], "population": len(pop),
           "eligible": len(elig), "tasks": [{"id": i, "doc": byid[i]["doc"], "gold_op": byid[i]["gold_ops"][0],
                                             "tokens": sizes[i]} for i in draw]}
    ev = [sizes[i] for i in draw]
    for r in RENDERS:
        print(f"  drawn {r:18s} mean {statistics.mean(e[r] for e in ev):7.0f}")
    print("docs among drawn tasks:", len({byid[i]['doc'] for i in draw}),
          "swagger2:", sum(is_swagger2(load_doc(byid[i]['doc'])) for i in draw))
    if "--write" in sys.argv:
        json.dump(out, open(os.path.join(SUB, "harness", "tasks.json"), "w"), indent=1)
        print("wrote harness/tasks.json")


if __name__ == "__main__":
    main()
