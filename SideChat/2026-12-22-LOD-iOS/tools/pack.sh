#!/bin/bash
# usage: pack.sh mac|sim|ios   Builds the app from the clean source (clean.py) into packages/b232.
set -euo pipefail
export LOD_HOME="$(cd "$(dirname "$0")" && pwd)"; . "$LOD_HOME/env.sh"
cd "$L/clean"; . ./tools/rust-env.sh
export SKYARC_EXPERIMENT219=on SKYARC_BUILD="${SKYARC_BUILD:-232}" SKYARC_FAR_DATA="$L/data/far4" SKYARC_NATIVE_OUT="$L/packages/b${SKYARC_BUILD:-232}" CARGO_TARGET_DIR="$L/target-$1" CARGO_NET_OFFLINE=true
bash platform/Apple/build-native.sh "$1" > "$L/logs/pack-$1.log" 2>&1 || { grep -E "^error" -A8 "$L/logs/pack-$1.log" | head -60; tail -5 "$L/logs/pack-$1.log"; exit 1; }
tail -1 "$L/logs/pack-$1.log"
