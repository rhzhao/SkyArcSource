#!/bin/zsh
# About 15 s, 8 threads. Writes only here.
set -euo pipefail
cd "${0:A:h}"; export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
python3 -B prep.py > check/build.log 2>&1
nice ./probe > check/probe.log
python3 -B match.py > check/match.log & a=$!
python3 -B bounds.py > check/bounds.log & b=$!
wait $a; wait $b
