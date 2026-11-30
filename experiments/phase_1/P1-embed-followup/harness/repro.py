"""Reproduction gate: re-score from the cache the cells P1 recorded and require recall@10 to match P1's summaries.jsonl
exactly (every recorded own-scope row of the seven cells' P1-Cell forms that the cache can serve, per model and workload),
and the card's named values to three decimals. Cell 2 (the fallback) is checked structurally: composing it from the same
build twice reproduces the P1 hybrid cell exactly.
  python harness/repro.py [model:workload ...]   default: every combination below. Exit 1 on any mismatch."""
import json
import sys

from common import *  # noqa: F403
import score as S

P1 = MAIN / "experiments/phase_1/P1-retrieval/results/summaries.jsonl"
SPEC2NUM = {v: k for k, v in CELLS.items() if k != 2}
CARD_NAMED = {  # (model, workload, cell spec): recall@10 as the card quotes it
    ("bge-small", "w-guru", CELLS[1]): 0.877, ("bge-small", "w-rest", CELLS[1]): 0.594, ("bge-small", "w-soc", CELLS[1]): 0.777,
    ("bge-small", "w-rest", CELLS[3]): 0.661, ("bge-small", "w-soc", CELLS[3]): 0.788,
    ("3-large", "w-guru", CELLS[1]): 0.917, ("3-large", "w-guru", CELLS[7]): 0.965,
    ("3-large", "w-guru", CELLS[5]): 0.962, ("3-large", "w-guru", CELLS[6]): 0.970,
    ("3-large", "w-rest", CELLS[1]): 0.709, ("3-large", "w-rest", CELLS[7]): 0.713,
    ("3-large", "w-rest", CELLS[5]): 0.734, ("3-large", "w-rest", CELLS[6]): 0.728,
}
MODEL_OF = {"BAAI/bge-small-en-v1.5": "bge-small", "openai/text-embedding-3-large": "3-large"}

recorded = {}
for line in open(P1):
    r = json.loads(line)
    spec = ".".join(x for x in (r["cell"]["partition"], r["cell"]["embedded_text"], r["cell"]["breadcrumb"], r["cell"]["retriever"], r["cell"]["filter"]) if x)
    overall = next(b for b in r["breakdowns"] if b["by"] == "workload")
    if r["condition"] == "own" and spec in SPEC2NUM and r["embedding_model"] in MODEL_OF:
        decisive_ok = r["workload"] != "w-guru" or r["is_decisive"]
        if decisive_ok:
            recorded.setdefault((MODEL_OF[r["embedding_model"]], r["workload"], spec), []).append(
                (r["stage"], float(overall["recall"]["10"]), overall["queries"]))

want = [tuple(a.split(":")) for a in sys.argv[1:]] or sorted({(m, w) for m, w, _ in recorded})
bad = 0
checked = 0
corpora = {}
for model, workload in want:
    corpora.setdefault(workload, S.Corpus(workload))
    corpus = corpora[workload]
    for (m, w, spec), rows in sorted(recorded.items()):
        if (m, w) != (model, workload):
            continue
        try:
            result = S.run_standard(corpus, model, spec)
        except RuntimeError as error:
            print(f"SKIP {model} {workload} {spec}: {error}")
            continue
        got = S.mean(result)[0]
        for stage, was, queries in rows:
            ok = abs(got - was) < 1e-12 and len(result) == queries
            named = CARD_NAMED.get((model, workload, spec))
            named_ok = named is None or round(got, 3) == named
            checked += 1
            bad += not (ok and named_ok)
            print(f"{'OK  ' if ok and named_ok else 'FAIL'} {model:9s} {workload:7s} {spec:40s} {stage:12s} got {got:.17g} P1 {was:.17g} "
                  f"n {len(result)}/{queries}" + (f" card {named}" if named else ""))
    # structural check of the composed fallback: both members on the same build must equal P1's hybrid cell
    if model == "bge-small" and workload in ("w-soc", "w-guru"):
        a = S.run_fallback(corpus, model, CELLS[1], CELLS[1])
        b = S.run_standard(corpus, model, CELLS[1])
        same = all(a[k][:2] == b[k][:2] for k in b) and a.keys() == b.keys()
        checked += 1
        bad += not same
        print(f"{'OK  ' if same else 'FAIL'} fallback composition with identical members equals P1 cell 1 on {workload} ({len(b)} queries)")
print(f"checked {checked} rows, {bad} mismatches")
sys.exit(1 if bad else 0)
