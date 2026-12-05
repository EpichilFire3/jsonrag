#!/usr/bin/env bash
# The measuring step: score every (model, workload) from the shared embedding cache, three processes at a time.
# Run once, under:  epf3-slot --slots 3 -- harness/measure.sh
# Scoring is deterministic, so there is nothing to interleave; the arms run as separate processes of equal priority.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD/harness"
PY=/home/sahil/projects/jsonrag/.venv/bin/python
jobs=(
  "bge-small w-guru" "nomic w-guru" "3-large w-guru"
  "bge-small w-soc" "nomic w-soc"
  "bge-small w-big" "nomic w-big" "3-large w-big"
  "bge-small w-rest" "nomic w-rest" "3-large w-rest"
)
printf '%s\n' "${jobs[@]}" | xargs -P 3 -I{} bash -c 'set -- {}; timeout 5400 '"$PY"' harness/score.py $1 $2 > results/log.$1.$2.txt 2>&1 || echo "FAILED $1 $2"'
cat results/log.*.txt
# Edit: `json-rag -> jsonrag for consistency`
