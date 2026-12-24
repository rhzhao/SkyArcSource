#!/bin/bash
# LOD-01: run one built test directly. usage: VAR=.. lab.sh <test> <run id>
set -euo pipefail
L=/Volumes/SkyArcStorage/Diagnostics/LOD/01
bin=$(ls -t "$L"/target/release/build/sky-arc/*/out/sky_arc-* 2>/dev/null | grep -v '\.d$' | head -1)
export TMPDIR="$L/tmp" SKYARC_EXPERIMENT219=on SKYARC_MOBILE_BUDGET=1 LOD_DATA="$L/data" LOD_OUT="$L/runs" LOD_RUN="$2"
cd "$L/work/lod/graphics"
"$bin" "$1" --ignored --test-threads 1 --nocapture > "$L/logs/$2.log" 2>&1 || { tail -25 "$L/logs/$2.log"; exit 1; }
