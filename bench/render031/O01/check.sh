#!/bin/bash
# O01 correctness run. Main thread only, through serial.py. Never inside a flight block.
# Usage (from K): python3 -B serial.py bash build.sh meterO01 jobs/O01/meter
#                 python3 -B serial.py bash O01/check.sh meterO01 c01 [rounds>=2, default 4]
set -euo pipefail
V=/Volumes/SkyArcStorage; D=$V/Diagnostics/Metal217; M=$D/jobs/O01/meter/graphics/src/apple
[[ $1 =~ ^[a-zA-Z0-9_]+$ && $2 =~ ^[a-zA-Z0-9_]+$ ]]
grep -q 'O01 correctness' "$M/meter.rs"
mkdir -p "$D/jobs/O01/runs" "$D/jobs/O01/tmp"
out=$D/jobs/O01/runs/$2; mkdir "$out"
export TMPDIR=$D/jobs/O01/tmp METRICS=$out METER_MSL=$M/meter.metal CHECK_ROUNDS=${3:-4}
cp "$METER_MSL" "$out/"
shasum -a 256 "$D/bin/$1" "$M/meter.rs" "$METER_MSL" > "$out/sources.sha256"
st=0; "$D/bin/$1" apple::ray::meter::correctness --ignored --nocapture --exact --test-threads=1 > "$out/log" 2>&1 || st=$?
tail -4 "$out/log"
if grep -q '1 passed' "$out/log"; then date > "$out/ok"; fi
exit $st
