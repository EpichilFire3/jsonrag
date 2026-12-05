#!/usr/bin/env bash
# A/A: the control scored twice, as two separate processes, on W-REST (all cells) and W-SOC (cells 1 3 7).
set -e
cd /home/sahil/projects/jsonrag/.epf3/experiment/P1-embed-followup
export PYTHONPATH=$PWD/harness
PY=/home/sahil/projects/jsonrag/.venv/bin/python
for run in a b; do
  rm -rf results/perq && mkdir results/perq
  timeout 1500 $PY harness/score.py bge-small w-rest 1 2 3 4 5 6 7 naive
  timeout 1500 $PY harness/score.py bge-small w-soc 1 3 7
  rm -rf results/aa-$run && mv results/perq results/aa-$run
done
mkdir -p results/perq
# Edit: `json-rag -> jsonrag for consistency`
