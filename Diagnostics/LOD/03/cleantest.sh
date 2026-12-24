#!/bin/bash
# Unit tests of the clean source, apart from the laboratory build.
set -euo pipefail
export LOD_HOME="$(cd "$(dirname "$0")" && pwd)"; . "$LOD_HOME/env.sh"
cd "$L/clean"; . ./tools/rust-env.sh
export SKYARC_EXPERIMENT219=on CARGO_NET_OFFLINE=true TMPDIR="$L/tmp" CARGO_TARGET_DIR="$L/target-clean"
cargo test --offline --release -p sky-arc --no-default-features --features apple-native --lib -- --test-threads 4 > "$L/logs/clean-unit.log" 2>&1 || true
grep -E "^error|^warning: unused|FAILED|test result|never used" -A6 "$L/logs/clean-unit.log" | head -40
