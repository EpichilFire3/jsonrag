# P0-llm-screen harness

Run everything from the subrepo root with the subrepo venv (`.venv`, built with
`uv venv .venv --python 3.12` and `uv pip install "ruamel.yaml==0.19.1" "ruamel.yaml.clib==0.2.15"
"jsonpointer==3.10" tiktoken jsonschema httpx numpy exrex`). Every command is wrapped in `timeout`.
Corpus files are read from the main repo (`eval/corpus/data/w-guru`), never written.

| file | role |
|---|---|
| common.py | paths, key reading (keys.env, into this process only), corpus access, o200k_base counting, the operation unit |
| render.py | reference policies (pointers, inline-stub) and serialisations (minified, pretty, compact) |
| tasks.py | the task draw -> tasks.json (ids and gold operations only) |
| grade.py | the deterministic grader (rules in its docstring) |
| selftest.py | render round-trip and grader positive/negative checks |
| verify_corpus.py | the main repo's verify.py, with its VALIDATION.json redirected into the subrepo |
| llm.py | OpenRouter and Groq clients, response cache, costs.tsv, spend cap USD 2.00 |
| run.py | runs one arm: 5 calls per task (4 renders + stub-minified rep2), graded at once -> runs/<arm>.tsv |
| analyze.py | validity, C1, C2, A/A, decision rule, tokens, cost -> analysis.json |

The prompt template (system + user message) is `SYSTEM` and `USER` in run.py; it is identical for every render.

## Commands, one per stage

```sh
cd <subrepo>
# corpus check (before and after the run)
timeout 600 .venv/bin/python harness/verify_corpus.py work/VALIDATION.<before|after>.json
# harness self-test (renders, grader)
timeout 300 .venv/bin/python harness/selftest.py
# task draw (deterministic; reproduces harness/tasks.json)
timeout 300 .venv/bin/python harness/tasks.py
# dryrun / gate: 5 tasks per arm (dry-run responses are cached and reused by the measured run)
timeout 900 .venv/bin/python harness/run.py arms/<arm>/arm.json --tasks 5 --workers 3
# aa + measure: 40 tasks; the A/A cell (stub-minified rep2) runs inside every task block
timeout 5400 .venv/bin/python harness/run.py arms/<arm>/arm.json --tasks 40 --workers <3 for OpenRouter, 1 for Groq>
# analysis
timeout 300 .venv/bin/python harness/analyze.py --arms control,kimi,medium,small
# replay: clone the subrepo at the recommended commit into replay/ and rerun its 40-task measure there with a
# fresh cache (the replay clone has its own work/), beside the control
```

Arms differ only in `arms/<arm>/arm.json` (endpoint, model id, request parameters). The medium arm uses
`arm.json` (the ":free" endpoint) unless the gate moves it to `arm.paid.json`; the endpoint finally used is
written to `arms/medium/FINAL_MODEL`, which analyze.py reads.

Outputs: `runs/<arm>.tsv` (one row per call, no response text, committed), `costs.tsv` (one row per call,
committed), `analysis.json`; `work/` (gitignored) holds the cache, raw replies and renders, which contain
corpus text and are never committed.
