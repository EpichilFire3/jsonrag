# Architecture

## What this repo is

No source code yet. The repository holds only its agent tooling: the
commit gate, the ignore rules and the agent workflow pointers. This
section gets its paragraph when the first code lands.

## Codemap

None yet. Modules are listed here as they appear, at module level, not
file level.

## Boundaries and entry points

None yet.

## Invariants

- Nothing is committed on `main` directly. Work lands on a ticket branch,
  merges into `development`, and is promoted to `main`.
- Agent working directories (`.ship/`, `.recon/`, `.implement/` and the
  rest in `.gitignore`) and scratch folders are never committed.

## Vocabulary

None yet.

## Setup and CI

- Commit gate: `.pre-commit-config.yaml`, run by prek. Install the hooks
  once per clone with `prek install`; check the whole tree with
  `prek run --all-files`.
- No build, no test suite and no CI pipeline yet.
