#!/bin/zsh
# Static type check of M2 R2 against the current R2 sibling sources (stubs for metal/period/sky_world/render).
set -u
M=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R2/M2; J=${M:h}
export TMPDIR=$M/tmp PATH=/Volumes/SkyArcStorage/Library/SkyArc/Rust/cargo/bin:$PATH RUSTUP_HOME=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup
C=$M/tmp/check; S=$C/apple/solar219; rm -rf $S; mkdir -p $S
cp $J/P1/layout.rs $J/S1/upper.rs $J/S2/lower.rs $J/S3/index.rs $J/S6/dirty.rs $J/P2/upload.rs $J/C02/light07.rs $M/m2.rs $M/m2core.rs $S/
cp $M/tmp/work/clone/graphics/src/apple/solar219/mod.rs $S/mod.rs
rustc --edition 2021 --crate-type lib --emit=metadata -o $C/out.rmeta --extern metal=$C/libmetal.rlib --extern sky_world=$C/libsky_world.rlib $C/lib.rs > $M/tmp/typecheck.txt 2>&1
echo "rc=$?" >> $M/tmp/typecheck.txt
shasum -a 256 $S/*.rs >> $M/tmp/typecheck.txt
