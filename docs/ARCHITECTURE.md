# Architecture

## What this repo is

No product code yet. The repository holds its agent tooling (the commit
gate, the ignore rules and the agent workflow pointers), the json-rag
research paper and experiment plan under `docs/research/json-rag/`, the
tooling that rebuilds the evaluation corpus under `eval/corpus/`, and the
experiments that have run, under `experiments/`.

## Codemap

Modules are listed at module level, not file level.

- `docs/research/json-rag/`: the survey and reference design
  (`paper.md`), the library matrix, the claim ledger and the experiment
  plan (`experiments.md`).
- `eval/corpus/`: pinned sources (`sources.lock.json`), the
  fetch, build and verify scripts, `SHA256SUMS`, and the annotations
  written for this work (queries, gold labels, fixtures; no licence
  chosen yet, third-party notices in `annotations/NOTICE`). The built
  corpus goes to `eval/corpus/data/`, which is gitignored.
- `experiments/phase_<n>/<card>/`: one directory per experiment card,
  exactly as it ran: the approved card, the harness, the arm
  specifications, run ledgers without response text, the cost log, the
  analysis output, the verdict and the user's decision. `PROVENANCE.md`
  gives the source commit and a sha256 for every file.
  `experiments/phase_0/README.md` indexes phase 0.
- `docs/CONTEXT.md`: the glossary.

## Boundaries and entry points

No product code yet. The entry points are the corpus scripts
`eval/corpus/fetch.py`, `build.py` and `verify.py`, run with `uv run`
(each declares its dependencies inline), and each experiment's
harness, whose commands are in its `harness/README.md`.

## Invariants

- Nothing is committed on `main` directly. Work lands on a ticket branch,
  merges into `development`, and is promoted to `main`.
- Agent working directories (`.ship/`, `.recon/`, `.implement/` and the
  rest in `.gitignore`) and scratch folders are never committed.
- No third-party corpus file is committed or redistributed. Only
  `eval/corpus/data/` holds them, rebuilt from pinned URLs and verified
  against `SHA256SUMS`. The Spotify and TMDB specs and the Twitter API v2
  Postman collection are never sent to a hosted service that may train
  on inputs.
- An experiment directory is a record, not code to maintain: it is never
  cleaned, ported or deleted after its run, and its files keep matching
  the checksums in its `PROVENANCE.md`, so others can rerun it.

## Vocabulary

Terms are defined once, in `docs/CONTEXT.md`.

## Setup and CI

- Commit gate: `.pre-commit-config.yaml`, run by prek. Install the hooks
  once per clone with `prek install`; check the whole tree with
  `prek run --all-files`.
- Evaluation corpus: `uv run eval/corpus/fetch.py`, then `build.py`,
  then `verify.py`.
- No build, no test suite and no CI pipeline yet.
