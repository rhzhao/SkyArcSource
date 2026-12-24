#!/bin/bash
# Rebuild hierarchies offline. usage: LOD_HOME=.. pages.sh [page ids]; no ids = all 23.
set -euo pipefail
. ../env.sh
B="$L/target/lab/release/lodlab"; mkdir -p "$L/data/one"
if [[ $# -gt 0 ]]; then "$B" build "$L/data/pages" "$L/data/one" "$@"; exit; fi
"$B" build "$L/data/pages" "$L/data/one" 0 > "$L/tmp/one-b0.csv" & a=$!
"$B" build "$L/data/pages" "$L/data/one" 1 2 3 4 5 6 7 8 9 10 11 > "$L/tmp/one-b1.csv" & b=$!
"$B" build "$L/data/pages" "$L/data/one" 12 13 14 15 16 17 18 19 20 21 22 > "$L/tmp/one-b2.csv" & c=$!
wait $a; wait $b; wait $c
(cat "$L/tmp/one-b0.csv"; tail -n +2 "$L/tmp/one-b1.csv"; tail -n +2 "$L/tmp/one-b2.csv") > "$L/one.csv"
