#!/bin/bash
# LOD-01: build/run the isolated test copy. Never touches the formal project.
set -euo pipefail
L=/Volumes/SkyArcStorage/Diagnostics/LOD/01
cd "$L/work/lod"
. ./tools/rust-env.sh
export SKYARC_EXPERIMENT219=on CARGO_NET_OFFLINE=true TMPDIR="$L/tmp" CARGO_TARGET_DIR="$L/target"
args=(--offline --release -p sky-arc --no-default-features --features apple-native --lib)
if [[ "$1" = make ]]; then cargo test "${args[@]}" --no-run
else name="$1"; shift; cargo test "${args[@]}" "$name" -- --ignored --test-threads 1 --nocapture "$@"; fi
