#!/bin/bash
# Tests, tools, whole city, pictures. Stops at the first failure. iter.sh <run> <points> [truth] [shifts]
set -euo pipefail
export LOD_HOME=/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus; cd $LOD_HOME; . ../env.sh
(cd kit/sky-lod && CARGO_TARGET_DIR=$L/target/lab cargo test --release --lib > $L/logs/$1-unit.txt 2>&1) & t=$!
(cd kit_dbg/lab && CARGO_TARGET_DIR=$L/target/dbg cargo build --release > $L/logs/$1-dbg.txt 2>&1) & d=$!
wait $t || { grep -E "^error|panicked|FAILED" -A7 logs/$1-unit.txt | head -40; exit 1; }; wait $d; grep "test result" logs/$1-unit.txt
(cd kit/lab && CARGO_TARGET_DIR=$L/target/lab cargo build --release > $L/logs/$1-lab.txt 2>&1)
mkdir -p data/lod; s=$(date +%s); ../pages.sh; echo "city built in $(($(date +%s)-s)) s"
cd ..; LOD_ARMS=${ARMS:-today,0.5,1} LOD_POINTS=$2 LOD_TRUTH=${3:-16} LOD_SHIFTS=${4:-8} ./lab.sh lod01_quality $1
grep -v today opus/runs/$1/quality.csv
