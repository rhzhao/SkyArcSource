#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
cd "$S"
. ./tools/rust-env.sh
export CARGO_TARGET_DIR="$D/video-target"
cargo build --release --offline --manifest-path "$K/frames/Cargo.toml" --quiet
for x in "$@"; do
 test -f "$x/complete.json"
 "$CARGO_TARGET_DIR/release/sky-frames219" "$x/flight.mp4" "$x/native"
done
