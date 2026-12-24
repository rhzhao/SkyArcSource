#!/bin/bash
set -euo pipefail
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07
cd "$D/work/labwitness"
. ./tools/rust-env.sh
export SKYARC_EXPERIMENT219=on CARGO_NET_OFFLINE=true TMPDIR="$D/tmp" CARGO_TARGET_DIR="$D/target/native-$(pwd -P |shasum -a 256|cut -c1-20)"
export SKYARC_TEST_ROOT="$D/maclab"
args=(--offline --release --locked -p sky-arc --no-default-features --features apple-native --lib)
if [[ "$1" = make ]]; then
 cargo test "${args[@]}" --no-run
else
 test -n "$1"
 export SKYARC_TEST_ID="$1"; shift
 cargo test "${args[@]}" "apple::review::arc07_research231" -- --exact --ignored --test-threads 1 --nocapture "$@"
fi
