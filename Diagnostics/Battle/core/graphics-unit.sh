#!/bin/bash
set -eu
S=/Volumes/SkyArcStorage
D=$S/Diagnostics/Battle
export CARGO_TARGET_DIR=$S/Library/SkyArcBattle/target CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS=7 TMPDIR="$S/Temp/Battle/core"
. ./tools/rust-env.sh
cargo test --locked --release -p sky-arc --no-default-features --features dev --lib "$@" -- --nocapture
