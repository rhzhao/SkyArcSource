#!/bin/bash
set -eu
cd "$D/ops"
"$PY" repeat.py
"$PY" repeat159.py
"$PY" image-qc.py --final
"$RTB/node/bin/node" compare-pixels.cjs repeat
"$PY" verify-repeat.py
