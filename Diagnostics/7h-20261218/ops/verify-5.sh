#!/bin/bash
set -eu
export SKYARC_TWILIGHT_REVIEW=1
test ! -d "$Y/devTW5"
cargo test --locked -p sky-arc --release --lib >"$Y/dev5-tests.log" 2>&1
SKYARC_DEV_OUT="$Y/devTW5" cargo test --locked -p sky-arc --release --lib dev_render_review -- --ignored --nocapture >"$Y/devTW5.log" 2>&1
SKYARC_REVIEW="$Y/macTW5" cargo test --locked -p sky-arc --release --lib --no-default-features --features apple-native review_a1 -- --ignored --nocapture >"$Y/macTW5.log" 2>&1
unset SKYARC_TWILIGHT_REVIEW
bash "$B/conditions.sh" zoom02 11 zoom clear >"$H/ops/zoom02-eval.log" 2>&1
bash "$B/conditions.sh" weather9 06,07,10 > "$H/ops/weather9-eval.log" 2>&1
tail -n 3 "$Y/dev5-tests.log" "$Y/devTW5.log" "$Y/macTW5.log" "$H/ops/zoom02-eval.log" "$H/ops/weather9-eval.log"
