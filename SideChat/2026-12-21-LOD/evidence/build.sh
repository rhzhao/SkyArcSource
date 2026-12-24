#!/bin/bash
# Rebuild every hierarchy into data/lod, keeping the previous one as data/lod-<tag>.
set -euo pipefail
. /Volumes/SkyArcStorage/Diagnostics/LOD/01/env.sh
cd "$L"; (cd "$K/lab"; CARGO_TARGET_DIR="$L/target/lab" cargo build --release 2>&1 | grep -E "^error|Finished" -A8)
B="$L/target/lab/release/lodlab"
[[ -e "data/lod-$1" ]] && { echo "tag exists"; exit 1; }
mv data/lod "data/lod-$1"; mv data/build.csv "data/build-$1.csv"; mkdir data/lod
"$B" build data/pages data/lod 0 > tmp/b0.csv & a=$!
"$B" build data/pages data/lod 1 2 3 4 5 6 7 8 9 10 11 > tmp/b1.csv & b=$!
"$B" build data/pages data/lod 12 13 14 15 16 17 18 19 20 21 22 > tmp/b2.csv & c=$!
wait $a; wait $b; wait $c
(cat tmp/b0.csv; tail -n +2 tmp/b1.csv; tail -n +2 tmp/b2.csv) > data/build.csv
"$B" cut data/pages data/lod > data/cut.csv
[[ $(ls data/lod | wc -l) -eq 23 ]] && echo "23 pages built"
