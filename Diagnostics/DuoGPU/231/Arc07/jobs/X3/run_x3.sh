#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$SCRIPT_DIR/tmp"
export TMPDIR="$SCRIPT_DIR/tmp"
export PYTHONDONTWRITEBYTECODE=1
python3 -B "$SCRIPT_DIR/x3_core.py" "$@"
