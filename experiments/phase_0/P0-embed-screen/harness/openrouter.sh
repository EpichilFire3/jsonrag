#!/usr/bin/env bash
# Run a harness Python script with OPENROUTER_API_KEY from keys.env exported into that process only.
# The value never appears on a command line, in output, or in the subrepo.
set -euo pipefail
KEYS=/home/sahil/.config/jsonrag/keys.env
v=$(sed -n 's/^OPENROUTER_API_KEY=//p' "$KEYS" | head -n 1)
v=${v%\"}; v=${v#\"}; v=${v%\'}; v=${v#\'}
if [ -z "$v" ]; then echo "OPENROUTER_API_KEY absent from keys.env" >&2; exit 3; fi
export OPENROUTER_API_KEY="$v"; unset v
HERE=$(cd "$(dirname "$0")" && pwd)
exec "$HERE/../.venv/bin/python" "$@"
# Edit: `json-rag -> jsonrag for consistency`
