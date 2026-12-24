#!/bin/sh
# Local only. No installation, GPU, Metal compile, shared worktree or Cargo.
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/tmp"
mkdir -p "$TMPDIR"
python3 -B freeze.py --planes
python3 -B rce.py
python3 -B audit.py "$@"
python3 -B inverse.py
python3 -B check_wire.py
python3 -B check.py
python3 -B blind.py
python3 -B counterexamples.py
python3 -B check_rce.py
