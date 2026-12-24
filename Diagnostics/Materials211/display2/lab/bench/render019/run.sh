#!/bin/bash
# Usage run.sh name image|motion|stages|time candidates NN,NN...
set -eu
: "${X:?}" "${CARGO_TARGET_DIR:?}"
cd "$X/src189"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/m019"
export SKYARC_MOBILE_BUDGET=1 SKYARC_VARIANTS="$X/variants" SKYARC_TRIAL_DIR="$X/$1" SKYARC_TRIAL_MODE="$2" SKYARC_CANDIDATES="$3" SKYARC_DUO_VIEWS="$4"
[[ ! -e "$SKYARC_TRIAL_DIR" ]]
if [[ "$2" == stages ]]; then export SKYARC_STAGE_TIMES="$X/$1-passes.csv"; fi
cargo test -p sky-arc --locked --release --no-default-features --features apple-native --lib shader_cycle -- --ignored --nocapture --test-threads=1 > "$X/$1.log" 2>&1 || { tail -45 "$X/$1.log"; exit 1; }
grep -E 'period=|test result' "$X/$1.log"
