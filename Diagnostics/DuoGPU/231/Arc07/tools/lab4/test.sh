#!/bin/bash
set -eu
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07
for tag in fc glass; do
 (
 cd "$D/work/lab4-$tag"
 . ./tools/rust-env.sh
 export CARGO_NET_OFFLINE=true TMPDIR="$D/tmp" CARGO_TARGET_DIR="$D/target/lab4-$tag"
 export SKYARC_EXPERIMENT219=on
 cargo test --offline --release --locked -p sky-arc --no-default-features --features apple-native --lib review::strict_labels_4 -- --exact --test-threads 1
 ) > "$D/logs/lab4-$tag.log" 2>&1 || { tail -22 "$D/logs/lab4-$tag.log";exit 1; }
 grep 'test result' "$D/logs/lab4-$tag.log"
done
