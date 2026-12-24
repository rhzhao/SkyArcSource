#!/usr/bin/env bash
# Offline CPU-only self-test for X3 Round-3 (NO rustc, NO cargo, NO Metal/GPU).
set -euo pipefail
R3_DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$R3_DIR/tmp"
export TMPDIR="$R3_DIR/tmp"
export PYTHONDONTWRITEBYTECODE=1
python3 -B "$R3_DIR/export_fixture.py"
python3 -B "$R3_DIR/verify_cpu.py"
