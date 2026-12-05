# Harness: P1-embed-followup

Run from the subrepo root with the main repo's interpreter (read-only use): `PY=/home/sahil/projects/jsonrag/.venv/bin/python`,
`export PYTHONPATH=$PWD/harness`. Every command has a timeout. Nothing is written in the main repo except new entries in the shared
embedding cache `~/.cache/jsonrag/embeddings` (card). Secrets are read from `~/.config/jsonrag/keys.env` into the one process
that needs them (arms/nomic/kaggle.sh, arms/3-large/openrouter_embed.py) and never written.

## What the harness is

- `common.py`: P1's corpus loading, scopes, builds and cells, imported from the main repo (`experiments/phase_1/P1-retrieval/src`).
  W-GURU is the decision set (600 queries, 3,693 operations, 40 files), W-SOC 550 / 2,750, W-BIG 300 / 3,056, W-REST 157 / 94.
- `inventory.py`: the unique dense-member texts of the card's cells per workload and model, the cache misses (`cache/jobs/*.jsonl`).
- `score.py`: scoring from the cache with P1's own `answer` for every P1 Cell (cells 1, 3-7 and the naive floor) and a composed
  retriever for cell 2 (dense member on terse.none entries, BM25-ident member on terse.long entries, reciprocal rank fusion as
  P1's `HybridRetriever`). It refuses to embed: a missing vector raises. Output: `results/perq/<model>.<workload>.<cell>.json`.
- `repro.py`: the reproduction gate. Rescoring from the cache must equal P1's `summaries.jsonl` recall@10 (|diff| < 1e-12, same query
  count) for every recorded own-scope row of the cells, and the card's named three-decimal values; plus a structural check that the
  composed fallback with identical members equals P1's cell 1. Exit 1 on any mismatch.
- `truncation.py`: share of dense texts over each model's input limit (`flag_truncated`'s rule), per workload and build.
- `analyze.py`: tables, the #51 rule, the E x M interaction, cell 2 beside cell 1, the #52 rule, paired bootstrap (10,000 resamples, seed 20261127).
- `measure.sh`: the measuring step. `ledger.py`: appends rows to `results.tsv`.

## Commands, one per stage (rerun any ledger row with these)

```sh
# inventory of what each model still has to embed (untimed)
timeout 3000 $PY harness/inventory.py w-rest w-big w-guru w-soc
# reproduction gate (dry run on the control; gate before any new number counts)
timeout 5000 $PY harness/repro.py
# truncation shares
timeout 3000 $PY harness/truncation.py
# noise floor (A/A): rescore the control twice, as two separate processes, and compare every per-query value
timeout 5400 epf3-slot --slots 2 -- bash -c 'for i in a b; do ($PY harness/score.py bge-small w-rest 1 2 3 4 5 7 naive; mv results/perq results/perq.aa-$i; mkdir results/perq) ; done'
# measure: all arms, all workloads, one wrapper grant (3 slots: three scoring processes at a time)
timeout 7200 epf3-slot --slots 3 -- harness/measure.sh
# analysis
timeout 600 $PY harness/analyze.py
```

`n` for `epf3-slot` is 3: the measuring step keeps three single-threaded scoring processes busy (numpy brute-force cosine, bm25s).
Embedding (arms, not harness) is in `arms/*/README` lines of notes.md and `arms/nomic/`.

The measure command per arm is identical except for the model argument of `score.py` (`bge-small`, `nomic`, `3-large`); the naive arm is
the `naive` cell, model-free, scored once under bge-small. The control's vectors are the cache entries P1 wrote.

Edit: `json-rag -> jsonrag for consistency`
