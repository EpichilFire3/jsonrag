#!/bin/sh
# Full draw including the 20 new W-GURU documents (guru-71..90), in select/docs.txt order.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
SEL="$HERE/../../select"
cd "$HERE"
uv run -q draw.py --lock "$SEL/lock_entries.json" \
  --new-docs $(cut -f1 "$SEL/docs.txt" | sed "s|^|$SEL/downloads/raw/|")
