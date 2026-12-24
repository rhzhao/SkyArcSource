#!/bin/bash
set -e
. ./tools/rust-env.sh
p=/tmp/skyarc159
cargo test --offline --release --locked --manifest-path crates/sky-aero-sys/Cargo.toml > "$p/diff-check.log" 2>&1 || { tail -20 "$p/diff-check.log"; exit 1; }
cargo test --offline --release --locked -p sky-aero >"$p/aero-check.log" 2>&1 || { tail -20 "$p/aero-check.log"; exit 1; }
cargo build --offline --locked --release -p sky-replay --examples >"$p/ex-build.log" 2>&1
"$CARGO_TARGET_DIR/release/examples/flight_audit" "$p/flight-final.csv" > "$p/flight-final.log"
cmp "$p/flight-final.csv" "$p/flight-preperf.csv"
cp "$CARGO_TARGET_DIR/release/examples/flow_audit" "$p/r161-bench"
python3 "$p/measure.py" "$p/slip-cost.csv"
