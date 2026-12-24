#!/bin/zsh
# About 45 s. At most 12 threads. Writes only here.
set -euo pipefail
cd "${0:A:h}"; export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
python3 -B prep.py > check/build.log
./half pick64 base 3 325,565,595,601,610 > check/pick64.log & a=$!
./half pick32 alt 3 325 > check/pick32.log & b=$!
wait $a; wait $b
nice ./half all32 alt 6 > check/all32.log & a=$!
NEARLOG=1 nice ./half all64 base 6 > check/all64.log 2> check/near.log & b=$!
wait $a; wait $b
python3 -B check.py > check/check.log & a=$!
python3 -B summarize.py > check/summary.log & b=$!
wait $a; wait $b
