#!/bin/zsh
# Rebuild and repeat every check. Independent parts run together, 12 threads at most.
set -euo pipefail
cd "${0:A:h}"; export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
python3 -B build.py
T=$(python3 -B -c "print(','.join(str(j+1) for j in range(690) if 7.37<=(j-60)/30<9.6))")
S=$(python3 -B -c "print(','.join(map(str,range(61,691,10))))")
JOBS=6 nice ./oracle all > check/all.log & a=$!
( JOBS=3 SECOND=1 nice ./oracle town $T > check/second-town.log; JOBS=3 SLACK=0.00390625 nice ./oracle s256 $T > check/s256.log ) & b=$!
( JOBS=3 SECOND=1 nice ./oracle spread $S > check/second-spread.log; JOBS=3 SLACK=0.0625 nice ./oracle s16 $T > check/s16.log; nice ./oracle probe 211,300,325,350,490,565,610 8 > check/probe.log; JOBS=1 SECOND=1 MUTATE_GAP=-2 nice ./oracle mut 325 > check/mutate.log ) & c=$!
wait $a; wait $b; wait $c
python3 -B gate.py | tee check/gate.log
python3 -B summarize.py > check/summary.log
python3 -B history.py > check/history.log
