#!/bin/bash
# Parent only, run under the Sprint217 serial lock. No Cargo or Metal.
set -eu
cd "$(dirname "$0")"
export TMPDIR="$PWD"
lib=/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock/target/release/build
exe=${1:-fx11}
test ! -e "$exe" || { echo "choose a new binary filename" >&2; exit 2; }
"${RUSTC:-rustc}" --edition=2021 -C opt-level=3 -C lto=thin -C codegen-units=8 \
  --extern glam="$lib/glam/a9b74585eb23c0a3/out/libglam-a9b74585eb23c0a3.rlib" \
  --extern sky_world="$lib/sky-world/cf9e090bb13c7919/out/libsky_world-cf9e090bb13c7919.rlib" \
  --extern objc="$lib/objc/c16b321a9d6d3145/out/libobjc-c16b321a9d6d3145.rlib" \
  -L dependency="$lib/libc/cfb6ec797965ef39/out" \
  -L dependency="$lib/malloc_buf/62946fa57b315390/out" \
  bench.rs -o "$exe"
