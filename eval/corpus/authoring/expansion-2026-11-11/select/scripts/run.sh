#!/usr/bin/env bash
# Replicates the 2026-11-11 w-guru expansion draw. Run from anywhere; writes only under select/.
set -euo pipefail
S=$(cd "$(dirname "$0")/.." && pwd); C=$(cd "$S/../../../../eval/corpus" && pwd)
uv venv -q "$S/.venv" --python 3.12 && uv pip install -q --python "$S/.venv/bin/python" ruamel.yaml==0.19.1 ruamel.yaml.clib==0.2.15
mkdir -p "$S/downloads" "$S/work"
if [ ! -d "$S/downloads/openapi-directory" ]; then
  git clone -q --filter=blob:none --no-checkout --sparse https://github.com/APIs-guru/openapi-directory "$S/downloads/openapi-directory"
  git -C "$S/downloads/openapi-directory" sparse-checkout set --no-cone '/APIs/**/openapi.yaml' '/APIs/**/swagger.yaml'
  git -C "$S/downloads/openapi-directory" -c advice.detachedHead=false checkout -q f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49
fi
P="$S/.venv/bin/python -I"; G="$S/downloads/openapi-directory"; cd "$S/work"
$P "$S/scripts/guru_census.py" "$G" "$S/work/guru_census.jsonl"
$P "$S/scripts/lic_census.py" "$G" "$S/work/guru_census.jsonl" "$S/work/guru_licences.jsonl"
$P "$S/scripts/expand_guru.py" "$G" "$S/work/guru_census.jsonl" "$S/work/guru_licences.jsonl" "$C" "$S"
$P "$S/scripts/lock_entries.py" "$S/licences.json" "$S/downloads/raw" "$G" "$S/lock_entries.json"
