#!/bin/bash
set -euo pipefail
cd "$D/ops"
"$PY" analyze.py --final > "$D/logs/measured.txt"
"$PY" equal.py --final
"$PY" confidence.py
"$PY" compare-groups.py
"$PY" publish.py
"$PY" gallery.py --final
"$RTB/node/bin/node" test-gallery.cjs --final
