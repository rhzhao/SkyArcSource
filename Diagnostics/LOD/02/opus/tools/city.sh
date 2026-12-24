#!/bin/bash
# Whole city with one tool, split like pages.sh. city.sh <lodlab> <outdir> : wall seconds, CPU seconds
set -euo pipefail
B=$1; O=$2; D=/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus/data/pages; mkdir -p "$O"; export TIMEFORMAT="$(basename "$O"): %R s wall, %U s CPU"
time ( "$B" build $D "$O" 0 > "$O/b0.csv" & "$B" build $D "$O" 1 2 3 4 5 6 7 8 9 10 11 > "$O/b1.csv" & "$B" build $D "$O" 12 13 14 15 16 17 18 19 20 21 22 > "$O/b2.csv" & wait )
(cat "$O/b0.csv"; tail -n +2 "$O/b1.csv"; tail -n +2 "$O/b2.csv") > "$O.csv"
