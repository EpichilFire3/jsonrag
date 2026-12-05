# P0-llm-frontier harness

The files README.md, analyze.py, common.py, grade.py, llm.py, render.py, run.py, selftest.py, tasks.json,
tasks.py and verify_corpus.py are copied byte for byte from
/home/sahil/projects/jsonrag/.experiment/P0-llm-screen at tag `harness-lock`
(`git -C <P0-llm-screen> archive harness-lock harness/ | tar -x -C <this subrepo>`); README.md there is the
copied harness's own README. Two files are added for this card and are frozen at this subrepo's
`harness-lock`:

| file | role |
|---|---|
| cap_launch.py | sets llm.SPEND_CAP to the card's USD 1.50, then runs harness/run.py unchanged |
| compare.py | frontier vs the two carried arms (read from P0-llm-screen/runs, read-only); the card's agree/diverge rule |

Venv: `uv venv .venv --python 3.12` and `uv pip install "ruamel.yaml==0.19.1" "ruamel.yaml.clib==0.2.15"
"jsonpointer==3.10" "tiktoken==0.14.0" "jsonschema==4.26.0" "referencing==0.37.0" "httpx==0.28.1"
"numpy==2.5.4" "exrex==0.12.0" "regex==2026.11.9"` (the source venv's versions).
Every command runs from the subrepo root with `PYTHONDONTWRITEBYTECODE=1`, so nothing is written under the
main repo's eval/corpus.

## Commands, one per stage

```sh
cd /home/sahil/projects/jsonrag/.experiment/P0-llm-frontier
export PYTHONDONTWRITEBYTECODE=1
# gate: tasks.json identical to the source
sha256sum harness/tasks.json   # must be feb42aaeb24dae3c60048075f614828501bd56c4e5086d8f035927ecf5791ab1
# gate: corpus check, before and after the run
timeout 600 .venv/bin/python harness/verify_corpus.py work/VALIDATION.<before|after>.json
# gate: harness self-test
timeout 300 .venv/bin/python harness/selftest.py
# credit balance, before and after (prints total_credits, total_usage only)
timeout 60 .venv/bin/python -c "import sys; sys.path.insert(0,'harness'); import llm; print(llm.credits())"
# dryrun: 5 tasks x 5 calls (replies cached; the measured run reuses them)
timeout 900 .venv/bin/python harness/cap_launch.py arms/frontier/arm.json --tasks 5 --workers 3
# aa + measure: 40 tasks x 5 calls (the A/A cell, stub-minified rep2, runs inside every task block)
timeout 1200 .venv/bin/python harness/cap_launch.py arms/frontier/arm.json --tasks 40 --workers 3
# analysis: frontier alone with the copied analyzer, then the card's comparison
timeout 300 .venv/bin/python harness/analyze.py --arms frontier --out analysis.json
timeout 300 .venv/bin/python harness/compare.py
```

No replay (card: one pass).

## Amendment 1 (tag `harness-lock-2`, 2026-11-09)

The card was revised from anthropic/claude-sonnet-5.5 to anthropic/claude-sonnet-5 (reasoning effort "none").
The only harness change: compare.py's `--frontier-model` default is now `anthropic/claude-sonnet-5`, so the
`compare.py` command above selects the revised arm's rows. No copied file changed. Rows voided: the
harness-lock gate rows (tasks sha, selftest, verify before and after) are rerun at harness-lock-2; the
sonnet-5.5 gate row belongs to the superseded card.

Edit: `json-rag -> jsonrag for consistency`
