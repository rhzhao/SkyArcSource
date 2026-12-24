#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/tmp"
mkdir -p "$TMPDIR"
if [ "${1:-}" = "--r10" ]; then
    python3 -B -c 'import r8_controls as old; old.matrix(); old.static()'
    python3 -B r9_controls.py
    python3 -B r10_controls.py
    exit 0
fi
python3 -B negative.py
python3 -B selftest.py
python3 -B nora_check.py
python3 -B gi_negative.py

python3 -B r3_controls.py
python3 -B ec_controls.py

python3 -B r4_controls.py

python3 -B r5_controls.py

python3 -B r6_controls.py

python3 -B r7_controls.py

python3 -B r8_controls.py

python3 -B r9_controls.py

python3 -B r10_controls.py
