#!/bin/bash
set -eu
cd "$S"
source tools/rust-env.sh
export CARGO_TARGET_DIR="$U/frames-build" CARGO_NET_OFFLINE=true
cargo build --release --offline --manifest-path "$K/DUO218/frames/Cargo.toml"
cd "$U/screen"
for d in "$@";do
 test -f "$d/complete.json" || continue
 if ! test -f "$d/native/ok";then
  "$CARGO_TARGET_DIR/release/sky-frames218" "$U/screen/$d/flight.mp4" "$U/screen/$d/native"
 fi
done
