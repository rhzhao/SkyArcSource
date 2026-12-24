#!/bin/bash
set -euo pipefail
dst="$H/conditions/fallback-proof"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/fallback020" SKYARC_MOBILE_BUDGET=1 SKYARC_FAIL_TEST=0
if ! grep -q 'fn night_dock_020' "$dst/src/graphics/src/apple/review.rs";then python3 "$B/phone/window_light.py" "$dst/src";fi
cd "$dst/src"
for n in {1..6};do
 export SKYARC_DOCK="$dst/dock$n"
 test ! -d "$SKYARC_DOCK"
 cargo test --locked -p sky-arc --release --lib --no-default-features --features apple-native night_dock_020 -- --ignored --nocapture >"$SKYARC_DOCK.log" 2>&1 || { tail -23 "$SKYARC_DOCK.log";exit 1; }
 grep -F '1 passed' "$SKYARC_DOCK.log"
done
