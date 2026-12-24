#!/bin/zsh
# About 20 s, 6 threads. Writes only here.
set -euo pipefail
cd "${0:A:h}"; export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
python3 -B prep.py > check/build.log 2>&1
nice ./oracle > check/oracle.log
python3 -B gate.py > check/gate.log
