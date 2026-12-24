#!/bin/sh
# 0.10.20 · 05 proxy: unit + scenario tests and a small measurement.
# Run from SkyArcEngine/. CPU only; no GPU, no device.
set -eu
export TMPDIR="${TMPDIR:-/Volumes/SkyArcStorage/Temp/metal020}"
OUT="${OUT:-/Volumes/SkyArcStorage/Diagnostics/0.10.20/metal/proxy}"
. tools/rust-env.sh
mkdir -p "$TMPDIR" "$OUT"
rustc --edition 2021 --test -O graphics/src/world/proxy.rs -o "$TMPDIR/proxy_unit"
rustc --edition 2021 --test -O bench/render020/proxy/scenario.rs -o "$TMPDIR/proxy_scenario"
rustc --edition 2021 --crate-type rlib --crate-name sky_world -O crates/sky-world/src/lib.rs -o "$TMPDIR/libsky_world.rlib"
rustc --edition 2021 -O bench/render020/proxy/measure.rs --extern sky_world="$TMPDIR/libsky_world.rlib" -o "$TMPDIR/proxy_measure"
{ rustc --version; shasum -a 256 graphics/src/world/proxy.rs bench/render020/proxy/*.rs graphics/assets/cabin.mesh; } > "$OUT/inputs.txt"
"$TMPDIR/proxy_unit" 2>&1 | tee "$OUT/unit.txt"
"$TMPDIR/proxy_scenario" 2>&1 | tee "$OUT/scenario.txt"
"$TMPDIR/proxy_measure" graphics/assets/cabin.mesh | tee "$OUT/measure.jsonl"
