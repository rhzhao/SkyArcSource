#!/bin/bash
set -euo pipefail
dir="$H/conditions/night-proof-$1"
export SKYARC_NIGHT_REVIEW="$dir" SKYARC_MOBILE_BUDGET=1
cargo test --locked -p sky-arc --release --lib --no-default-features --features apple-native compare_night_libraries -- --ignored --nocapture > "$dir.log" 2>&1 || { tail -22 "$dir.log";exit 1; }
"$PY" "$B/night_review.py" "$dir" | tee "$dir/results.txt"
