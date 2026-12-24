#!/bin/zsh
# CPU only (rustc, no cargo, no GPU). ./run.sh t...  seconds on the Nora clock
set -e
cd "${0:A:h}"; export TMPDIR=${PWD:h}/tmp; T=$TMPDIR
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust; B=$R/target/release/build; rc=$R/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
[[ -f $T/libsky_world.rlib ]] || $rc --edition=2024 -O -Aunused --crate-type rlib --crate-name sky_world /Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/crates/sky-world/src/lib.rs -o $T/libsky_world.rlib
python3 gen.py
a=(--edition=2021 -O -Aunused -Adead_code census.rs -o $T/census --extern sky_world=$T/libsky_world.rlib)
a+=(--extern glam=$B/glam/a9b74585eb23c0a3/out/libglam-a9b74585eb23c0a3.rlib)
a+=(--extern flate2=$B/flate2/21e91b89807056fe/out/libflate2-21e91b89807056fe.rlib)
a+=(--extern bytemuck=$B/bytemuck/65172d6a0498580e/out/libbytemuck-65172d6a0498580e.rlib)
for n in bytemuck_derive miniz_oxide adler2 simd-adler32 crc32fast cfg-if; do for d in $B/$n/*/out; do a+=(-L dependency=$d); done; done
$rc $a
$T/census "$@"
