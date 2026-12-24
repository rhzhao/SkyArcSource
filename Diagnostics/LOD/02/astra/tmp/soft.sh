#!/bin/bash
# Rebuild hierarchies offline. usage: LOD_HOME=.. pages.sh [page ids]; no ids = all 23.
set -euo pipefail
. ../env.sh
B="$L/target/lab/release/lodlab"; mkdir -p "$L/data/soft"
if [[ $# -gt 0 ]]; then "$B" build "$L/data/pages" "$L/data/soft" "$@"; exit; fi
"$B" build "$L/data/pages" "$L/data/soft" 0 > "$L/tmp/soft-b0.csv" & a=$!
"$B" build "$L/data/pages" "$L/data/soft" 1 2 3 4 5 6 7 8 9 10 11 > "$L/tmp/soft-b1.csv" & b=$!
"$B" build "$L/data/pages" "$L/data/soft" 12 13 14 15 16 17 18 19 20 21 22 > "$L/tmp/soft-b2.csv" & c=$!
wait $a; wait $b; wait $c
(cat "$L/tmp/soft-b0.csv"; tail -n +2 "$L/tmp/soft-b1.csv"; tail -n +2 "$L/tmp/soft-b2.csv") > "$L/soft.csv"
