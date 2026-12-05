#!/usr/bin/env bash
set -e
cd /home/sahil/projects/jsonrag/.epf3/experiment/P1-embed-followup/replay
export PYTHONPATH=$PWD/harness
PY=/home/sahil/projects/jsonrag/.venv/bin/python
mkdir -p results/perq
( timeout 3000 $PY harness/score.py bge-small w-big 1 2 3 4 5 6 7 > results/log.bge.big.txt 2>&1 ) &
( timeout 3000 $PY harness/score.py 3-large w-big 1 2 3 4 5 6 7 > results/log.3l.big.txt 2>&1 ) &
( timeout 3000 $PY harness/score.py bge-small w-guru 1 7 > results/log.bge.guru.txt 2>&1;  timeout 3000 $PY harness/score.py 3-large w-guru 1 7 > results/log.3l.guru.txt 2>&1 ) &
wait
cat results/log.*.txt
# Edit: `json-rag -> jsonrag for consistency`
