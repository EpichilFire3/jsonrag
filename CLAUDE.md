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
- Coverage: a coverage measurement is optional unless merging into main; the CPU limit (`heavy-setup`, 30 seconds) is off under it.
- Wide-run command: `epf3-slot --slots 4 -- uv run --frozen pytest -n auto -q -p no:cacheprovider -ra -m "not p1"` (`p1` marks the finished phase 1 experiment's tests, every test under tests/p1_retrieval; the full suite runs them and a radius selection includes them).
- Real-data tier command: `epf3-slot --slots 4 -- uv run --frozen pytest -n auto -q -p no:cacheprovider -ra --realdata -m realdata`. Tests marked `realdata` read the real corpus or the real embedding model and are deselected in every run, whichever way it selected them, unless it passes `--realdata`; the full-suite command above therefore leaves them out, and a bare `--realdata` adds them to any run.
- Before each merge into main, run the recall parity file once: `epf3-slot --slots 4 -- uv run --frozen pytest -n auto -q -p no:cacheprovider -ra --realdata -m realdata tests/retriever/test_recall_parity.py`
  (12 cases, about 6 minutes). It holds recall@10 to the recorded figures, and no run without `--realdata` selects it. The rest of the real-data tier is no merge gate.
- Always-run tests: tests/remote/test_client_factory_bypass.py
- Integration branch: development. Only main is protected: nothing is committed on main directly.
- When compacting, keep the run's slug, its ledger paths and the pending question; the ledgers hold the rest.
