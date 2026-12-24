#!/bin/bash
set -eu
cd "$W"
. tools/rust-env.sh
export CARGO_TARGET_DIR="$SSD/Library/SkyArc/Rust/target-compare-159"
export SKYARC_APP_DIR="$D/packages/159final-unsigned" CLANG_MODULE_CACHE_PATH="$TEMP_ROOT/ModuleCache159" SWIFT_MODULECACHE_PATH="$TEMP_ROOT/ModuleCache159"
export CARGO_NET_OFFLINE=true
cd "$D/src/159"
bash platform/Apple/build-flight.sh iphone
