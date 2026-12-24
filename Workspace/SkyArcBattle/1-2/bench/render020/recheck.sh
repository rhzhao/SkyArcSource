#!/bin/bash
# bash recheck.sh night m1 motion ANOZ 48,49,54
set -euo pipefail
src="$PWD"; b="$src/bench/render019"; top="$H/msl"
export SKYARC_MOBILE_BUDGET=1 SKYARC_VARIANTS="$top/$1" SKYARC_TRIAL_DIR="$top/$2" SKYARC_TRIAL_MODE="$3" SKYARC_CANDIDATES="$4" SKYARC_DUO_VIEWS="$5"
unset SKYARC_D_BASE SKYARC_STAGE_TIMES
if [[ "$1" == day || "$1" == split || "$1" == repair ]];then export SKYARC_D_BASE=1; fi
if [[ "$3" == stages ]];then export SKYARC_STAGE_TIMES="$top/$2-passes.csv"; fi
test ! -e "$SKYARC_TRIAL_DIR"
( cd "$SKYARC_VARIANTS"; shasum -a 256 -c hashes >/dev/null )
(
cd "$top/src"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/confirm020"
cargo test --locked -p sky-arc --release --no-default-features --features apple-native --lib shader_cycle -- --ignored --test-threads=1 --nocapture
) >"$top/$2.log" 2>&1 || { tail -30 "$top/$2.log"; exit 1; }
if [[ "$3" == motion || "$3" == image ]];then
 "$PY" -B "$b/diff.py" "$SKYARC_TRIAL_DIR"
fi
if [[ "$3" == time ]];then
 "$PY" -B "$src/bench/render013/analyze.py" "$SKYARC_TRIAL_DIR/raw.csv" "$SKYARC_TRIAL_DIR/out"
fi
