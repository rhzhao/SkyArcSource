#!/bin/zsh
# SEA: re-apply patch to a fresh copy, extract module, build and run CPU evidence.
set -e
D=/Volumes/SkyArcStorage/Diagnostics/Materials211/jobs/SEA; F=/Volumes/SkyArcStorage/Diagnostics/Materials211/frozen
S=/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render025/SEA
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
export TMPDIR=$D/tmp
rm -rf $D/test/graphics; mkdir -p $D/test/graphics/src
cp -R $F/graphics/src/apple $D/test/graphics/src/; cp -R $F/graphics/shaders $D/test/graphics/
(cd $D/test && python3 -B $S/patch.py $D/test)
cd $D/harness
awk '/^pub\(super\) mod sea_proof \{/{f=1} f' $D/test/graphics/src/apple/scene.rs > sea_proof.rs
$R --edition 2021 -C opt-level=3 --extern glam=$D/lib/libglam.rlib --extern sky_world=$D/lib/libsky_world.rlib main.rs -o sea_evidence 2>&1 | grep -E "^(error|warning)" -A6 || true
$R --edition 2021 --test -C opt-level=3 --extern glam=$D/lib/libglam.rlib --extern sky_world=$D/lib/libsky_world.rlib main.rs -o sea_tests 2>&1 | grep -E "^error" -A6 || true
./sea_tests 2>&1 | tail -6
mkdir -p ${1:-$D/out}; ./sea_evidence ${1:-$D/out} 2>&1 | grep -v "done$"
