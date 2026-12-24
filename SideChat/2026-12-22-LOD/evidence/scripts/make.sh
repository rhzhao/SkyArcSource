#!/bin/bash
# Compile the isolated engine copy and the offline tool of one worker.
set -euo pipefail
. "$(dirname "$0")/env.sh"
(cd "$K/lab" && CARGO_TARGET_DIR="$L/target/lab" cargo build --release 2>&1 | grep -E "^(error|warning: unused)|Finished" -A8)
cd "$L/engine"; . ./tools/rust-env.sh
export SKYARC_EXPERIMENT219=on CARGO_NET_OFFLINE=true TMPDIR="$L/tmp" CARGO_TARGET_DIR="$L/target"
cargo test --offline --release -p sky-arc --no-default-features --features apple-native --lib --no-run 2>&1 | grep -E "^error|Finished|could not" -A12
