#!/bin/bash
# Run one engine laboratory test. usage: LOD_HOME=.. [LOD_ARMS=.. LOD_POINTS=..] lab.sh <test> <new run id>
# Waits for the GPU lock: only one engine run on this Mac at a time.
set -euo pipefail
R="$(cd "$(dirname "$0")" && pwd)"; . "$R/env.sh"
bin=$(python3 -c 'import glob,os,sys
c=[p for p in glob.glob(sys.argv[1]+"/target/release/build/sky-arc/*/out/sky_arc-*") if "." not in os.path.basename(p) and os.access(p,os.X_OK)]
print(max(c,key=os.path.getmtime) if c else "")' "$L")
[[ -n "$bin" ]] || { echo "no engine test binary, run make.sh first"; exit 1; }
export SKYARC_EXPERIMENT219=on SKYARC_MOBILE_BUDGET=1 LOD_DATA="${LOD_DATA:-$L/data}" LOD_OUT="$L/runs" SKYARC_FAR="${SKYARC_FAR:-$L/data/far4}" LOD_RUN="$2"
cd "$L/engine/graphics"
/usr/bin/lockf -k "$R/../02/gpu.lock" "$bin" "$1" --ignored --test-threads 1 --nocapture > "$L/logs/$2.log" 2>&1 || { tail -25 "$L/logs/$2.log"; exit 1; }
