#!/usr/bin/env bash
# Offline CPU-only self-test for X3 Round-2 (NO rustc, NO cargo, NO Metal/GPU).
set -euo pipefail
R2_DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$R2_DIR/tmp"
export TMPDIR="$R2_DIR/tmp"
export PYTHONDONTWRITEBYTECODE=1
python3 -B "$R2_DIR/export_fixture.py"
python3 -B "$R2_DIR/verify_cpu.py"
