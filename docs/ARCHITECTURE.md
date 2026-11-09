# Architecture

## What this repo is

No product code yet. The repository holds its agent tooling (the commit
gate, the ignore rules and the agent workflow pointers), the json-rag
research paper and experiment plan under `docs/research/json-rag/`, and
the tooling that rebuilds the evaluation corpus under `eval/corpus/`.

## Codemap

Modules are listed at module level, not file level.

- `docs/research/json-rag/`: the survey and reference design
  (`paper.md`), the library matrix, the claim ledger and the experiment
  plan (`experiments.md`).
- `eval/corpus/`: pinned sources (`sources.lock.json`), the
  fetch, build and verify scripts, `SHA256SUMS`, and the annotations
  written for this work (queries, gold labels, fixtures), licensed
  CC BY 4.0. The built corpus goes to `eval/corpus/data/`, which is
  gitignored.

## Boundaries and entry points

None yet.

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

## Vocabulary

None yet.

## Setup and CI

- Commit gate: `.pre-commit-config.yaml`, run by prek. Install the hooks
  once per clone with `prek install`; check the whole tree with
  `prek run --all-files`.
- Evaluation corpus: `uv run eval/corpus/fetch.py`, then `build.py`,
  then `verify.py`.
- No build, no test suite and no CI pipeline yet.
