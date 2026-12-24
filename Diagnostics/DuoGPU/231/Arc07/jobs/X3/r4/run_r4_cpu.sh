#!/usr/bin/env bash
# Offline CPU-only runner for X3 Round-4 diagnostics (NO GPU, NO build, NO perf claims).
set -euo pipefail
R4_DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$R4_DIR/tmp"
export TMPDIR="$R4_DIR/tmp"
export PYTHONDONTWRITEBYTECODE=1
python3 -B "$R4_DIR/quad_rt_diag.py"
