#!/usr/bin/env bash
# Run the pinned Kaggle CLI with KAGGLE_API_TOKEN from keys.env exported into this process tree only.
# The value never appears on a command line, in output, or in the subrepo. No kaggle.json is written.
set -euo pipefail
KEYS=/home/sahil/.config/jsonrag/keys.env
v=$(sed -n 's/^KAGGLE_API_TOKEN=//p' "$KEYS" | head -n 1)
v=${v%\"}; v=${v#\"}; v=${v%\'}; v=${v#\'}
if [ -z "$v" ]; then echo "KAGGLE_API_TOKEN absent from keys.env" >&2; exit 3; fi
export KAGGLE_API_TOKEN="$v"; unset v
case "${1:-}" in auth|config) echo "refused: auth/config subcommands can print credentials" >&2; exit 4;; esac
exec uvx --from kaggle==2.2.5 --with six kaggle "$@"
# Edit: `json-rag -> jsonrag for consistency`
