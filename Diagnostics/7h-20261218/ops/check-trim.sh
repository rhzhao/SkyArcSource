#!/bin/bash
set -eu
dst="$H/conditions/fallback-proof"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/fallback020" SKYARC_MOBILE_BUDGET=1 SKYARC_FAIL_TEST=0
python3 "$B/phone/fix_material.py" "$dst/src"
cd "$dst/src"
for n in {1..6};do
 export SKYARC_DOCK="$dst/$1$n"
 test ! -d "$SKYARC_DOCK"
 cargo test --locked -p sky-arc --release --lib --no-default-features --features apple-native check_trim_020 -- --ignored --nocapture >"$SKYARC_DOCK.log" 2>&1 || { tail -17 "$SKYARC_DOCK.log"|cut -c1-500;exit 1; }
 grep -F '1 passed' "$SKYARC_DOCK.log"
done
