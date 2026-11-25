## Agent workflow

This repo uses the epf3 skills. Install them once per clone: clone epf3-skills
next to this repo and run `python3 skills/setup-skills/setup.py` there. The session brief
lists the lanes; start work through them.

- Codebase map: docs/ARCHITECTURE.md (committed) and .epf3/recon/index.md (derived). Ask Explore where
  things live; it reads the map first.
- Recurring bug classes and what prevents them: docs/MISTAKES.md. Read the entries whose Where matches the files you are changing.
- Full-suite command (what run-tests and ship run, parallel under xdist, through epf3-slot):
  `epf3-slot --slots 4 -- uv run --frozen pytest -n auto -q -p no:cacheprovider -ra`.
  The worker cap (`--maxprocesses=2`), the dist mode (`--dist=loadgroup`) and `--max-worker-restart=0` come from the
  root pytest config; the cap, not `--slots`, bounds the workers. A worker peaks at about 4.5 GB, so more than two
  run this 12 GB machine out of memory.
- Wide-run command: `epf3-slot --slots 4 -- uv run --frozen pytest -n auto -q -p no:cacheprovider -ra -m "not slow"` (slow tests read real W-BIG or full-corpus data and stay in the full run).
- Always-run tests: tests/remote/test_client_factory_bypass.py
- Integration branch: development. Only main is protected: nothing is committed on main directly.
- When compacting, keep the run's slug, its ledger paths and the pending question; the ledgers hold the rest.
