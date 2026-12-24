#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export SKYARC_MOBILE_BUDGET=1 SKYARC_POINTS=490 SKYARC_WARM=1 SKYARC_REPS=1 SKYARC_PERIOD=0 SKYARC_READ=1
for k in f1 split f2; do
  export SKYARC_LAB_GATE=F
  if [[ "$k" = split ]]; then export SKYARC_LAB_GATE=D3CUT; fi
  bash tools/dcut/run.sh "d3cut01-$k" >"logs/d3cut01-$k.log" 2>&1
  grep 'test result: ok' "logs/d3cut01-$k.log"
done
shasum -a256 maclab/d3cut01-*/*.bgra maclab/r2b-{f,tile}/490*.bgra
