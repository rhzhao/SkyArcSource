#!/bin/bash
set -euo pipefail
cd "$K"
export METRICS="$D/cal/$2" METER_MSL="$D/meter/graphics/src/apple/meter.metal" BATCHES="${3:-4}"
mkdir "$METRICS"
printf "METER_ISOLATED=%s\n" "${METER_ISOLATED:-0}" > "$METRICS/mode"
cp "$METER_MSL" "$METRICS/"
shasum -a 256 "$D/bin/$1" "$METER_MSL" > "$METRICS/sources.sha256"
"$D/bin/$1" apple::ray::meter::standalone --ignored --nocapture --exact --test-threads=1 > "$METRICS/log" 2>&1
grep '1 passed' "$METRICS/log"
date > "$METRICS/ok"
