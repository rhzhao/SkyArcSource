#!/bin/bash
set -eu
t="$Y/ship/mirror-test"
if ! test -d "$t";then 
  cp -cR "$Y/ship/frozen" "$t"
  echo 'include!("mirror_probe.rs");' >>"$t/graphics/src/apple/review.rs"
fi
cp "$B/mirror_probe.rs" "$t/graphics/src/apple"
export SKYARC_PLATES="$Y/ship/dye" SKYARC_MOBILE_BUDGET=1 CARGO_TARGET_DIR="$CARGO_TARGET_DIR/mirror020"
(cd "$t";cargo test --release --locked -p sky-arc --lib --no-default-features --features apple-native mirror_sampling_020 -- --ignored --nocapture) >"$t.log" 2>&1 || { tail -20 "$t.log";exit 1; }
"$PY" "$B/mirror_probe.py" "$SKYARC_PLATES"
