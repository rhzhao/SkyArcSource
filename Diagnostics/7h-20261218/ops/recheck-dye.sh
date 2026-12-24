#!/bin/bash
set -eu
t="$Y/ship/mirror-test"
export SKYARC_MOBILE_BUDGET=1 CARGO_TARGET_DIR="$CARGO_TARGET_DIR/mirror020"
for k in 2 3;do
 export SKYARC_PLATES="$Y/ship/dye$k"
 (cd "$t"; cargo test --release --locked -p sky-arc --lib --no-default-features --features apple-native mirror_sampling_020 -- --ignored --nocapture) >"$t$k.log" 2>&1
 sed "s/parent\/'mirror-matched'/parent\/'mirror-matched$k'/g" "$B/mirror_probe.py" > "$H/ops/dye-repeat.py"
 PYTHONPATH="$B" "$PY" "$H/ops/dye-repeat.py" "$SKYARC_PLATES"
done
