#!/bin/bash
set -euo pipefail
dir="$H/conditions/prime-cost"
test ! -e "$dir"
mkdir "$dir"
cp -cR "$H/conditions/first-pass/src" "$dir/src"
cd "$dir/src"
python3 -B "$SSD/Workspace/SkyArcEngine/bench/render020/phone/preparation.py"
for file in scene.rs review_conditions.rs; do
 diff -u "$Y/ship5/frozen/graphics/src/apple/$file" "graphics/src/apple/$file" >"$dir/$file.diff" || test $? = 1
done
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/prime020" SKYARC_CLEAR_ONLY=1 SKYARC_MOBILE_BUDGET=1
unset SKYARC_RASTER SKYARC_FIRST_PROBE SKYARC_FOV_CHECK SKYARC_KEEP
for shot in 06 07 20; do
   export SKYARC_DIRECT_CASE=$(((10#$shot-1)/14)) SKYARC_CASES=$(((10#$shot-1)%14+1))
   for case in untouched clear bind one facade town town-all masked-night masked async repeat; do
      unset SKYARC_PREFLIGHT
      case "$case" in
        untouched|repeat) ;;
        *) export SKYARC_PREFLIGHT="$case" ;;
      esac
      export SKYARC_CONDITIONS="$dir/$shot-$case"
      logfile="$SKYARC_CONDITIONS.log"
      cargo test --locked -p sky-arc --release --lib --no-default-features --features apple-native review_conditions -- --ignored --nocapture --test-threads=1 >"$logfile" 2>&1 || { tail -28 "$logfile";exit 1; }
      grep -qF 'hardware RT • 4947196 triangles' "$logfile"
      grep -qF '1 passed' "$logfile"
      echo "$shot $case $(grep '^PREP ' "$logfile" || true)"
   done
done
