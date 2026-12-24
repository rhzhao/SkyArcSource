#!/bin/bash
# Usage run.sh name image|motion|stages|time candidates NN,NN...
set -eu
: "${Y:?}" "${CARGO_TARGET_DIR:?}"
cd "$Y/src191"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/m020"
export SKYARC_MOBILE_BUDGET=1 SKYARC_VARIANTS="$Y/variants" SKYARC_TRIAL_DIR="$Y/$1" SKYARC_TRIAL_MODE="$2" SKYARC_CANDIDATES="$3" SKYARC_DUO_VIEWS="$4"
[[ ! -e "$SKYARC_TRIAL_DIR" ]]
if [[ "$2" == stages ]]; then export SKYARC_STAGE_TIMES="$Y/$1-passes.csv"; fi
cargo test -p sky-arc --locked --release --no-default-features --features apple-native --lib shader_cycle -- --ignored --nocapture --test-threads=1 > "$Y/$1.log" 2>&1 || { tail -45 "$Y/$1.log"; exit 1; }
grep -E 'period=|test result' "$Y/$1.log"
