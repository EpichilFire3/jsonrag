"""Per-arm correctness gate (after reproduction): it builds, it runs, its output has the control's shape.
For each model and workload, over cell 1 (hybrid) and cell 7 (dense) through P1's own `answer`:
  builds   every dense text and query vector the cell needs is in the cache (CacheOnly refuses to embed), finite, unit norm
  runs     one answer per query, every returned id valid (P1's is_returned_valid: distinct positions, all admitted), 10+ hits
  matches  the answered query ids equal the control's (bge-small) for the same workload
Cell 2 and the naive floor are gated the same way for the control and each embedding arm. Exit 1 on any failure.
  python harness/gate.py <model> <workload>..."""
import sys

import numpy as np

import score as S
from common import *  # noqa: F403
from p1_retrieval.indexes import Scope
from p1_retrieval.measures import answer

model = sys.argv[1]
bad = 0
for workload in sys.argv[2:]:
    corpus = Corpus(workload)  # noqa: F405
    control_ids = {q.id for q in corpus.queries}
    for number in (1, 7):
        spec = CELLS[number]  # noqa: F405
        c = cell(spec)  # noqa: F405
        vectors = S.vectors_for(model)
        pieces = corpus.pieces(Build.of(c))  # noqa: F405
        vectors.fill([t for p in pieces.values() for e in p.texts for t in e], "document")
        vectors.fill([q.text for q in corpus.queries], "query")
        view = vectors.view(None)
        norms = np.array([np.linalg.norm(v) for v in vectors._memo.values()])
        problems = []
        if not (np.isfinite(norms).all() and np.allclose(norms, 1, atol=1e-3)):
            problems.append("a vector is non-finite or not unit norm")
        ids, invalid = set(), 0
        for files, queries in corpus.scopes().items():
            scope = Scope([pieces[f] for f in files])
            for a in answer(c, scope, queries, view):
                ids.add(a.query.id)
                invalid += not a.is_returned_valid
                if len(a.hits) < min(10, len(scope.hits)):
                    problems.append(f"{a.query.id}: {len(a.hits)} hits")
        if invalid:
            problems.append(f"{invalid} answers with invalid ids")
        if ids != control_ids:
            problems.append("answered query ids differ from the control's")
        bad += bool(problems)
        print(f"{'OK  ' if not problems else 'FAIL'} gate {model} {workload} cell {number} vectors {len(vectors._memo)} answered {len(ids)}/{len(control_ids)} {problems}", flush=True)
    for number in (2, "naive"):  # cell 2 composed; the naive floor is model-free
        if number == "naive" and model != "bge-small":
            continue
        try:
            r = S.cell_run(corpus, model, number)
            ok = set(r) == control_ids and all(0 <= x[0] <= 1 and 0 <= x[1] <= 1 for x in r.values())
        except RuntimeError as error:
            ok, r = False, {}
            print("   ", error)
        bad += not ok
        print(f"{'OK  ' if ok else 'FAIL'} gate {model} {workload} cell {number} answered {len(r)}/{len(control_ids)}", flush=True)
sys.exit(1 if bad else 0)
