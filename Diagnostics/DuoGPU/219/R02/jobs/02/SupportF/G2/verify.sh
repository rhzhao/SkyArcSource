#!/bin/sh
set -eu
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR"
python3 -B controls.py
python3 -B controls.py --negative-controls --check
python3 -B selfcheck.py
python3 -B inventory.py > "$TMPDIR/inventory.replay.json"
cmp inventory.json "$TMPDIR/inventory.replay.json"
python3 -B freeze.py > "$TMPDIR/freeze.replay.log"
cmp freeze.log "$TMPDIR/freeze.replay.log"
echo 'PASS frozen support, scene and sealed source checks / inventory reproducible'
