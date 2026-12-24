#!/bin/bash
set -eu
export SKYARC_TWILIGHT_REVIEW=1
test ! -d "$Y/devTW4"
cargo test --locked -p sky-arc --release --lib >"$Y/dev4-tests.log" 2>&1
SKYARC_DEV_OUT="$Y/devTW4" cargo test --locked -p sky-arc --release --lib dev_render_review -- --ignored --nocapture >"$Y/devTW4.log" 2>&1
SKYARC_REVIEW="$Y/macTW4" cargo test --locked -p sky-arc --release --lib --no-default-features --features apple-native review_a1 -- --ignored --nocapture >"$Y/macTW4.log" 2>&1
unset SKYARC_TWILIGHT_REVIEW
bash "$B/conditions.sh" zoom01 11 zoom clear >"$H/ops/zoom01-eval.log" 2>&1
bash "$B/conditions.sh" weather4 06,07,10 > "$H/ops/weather4-eval.log" 2>&1
tail -n 3 "$Y/dev4-tests.log" "$Y/devTW4.log" "$Y/macTW4.log" "$H/ops/zoom01-eval.log" "$H/ops/weather4-eval.log"
