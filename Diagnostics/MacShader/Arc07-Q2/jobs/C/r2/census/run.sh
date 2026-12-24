#!/bin/zsh
# Optional, CPU only: rustc on one file, no cargo, no GPU. census/run.sh > census/census.csv
set -euo pipefail
cd "${0:A:h}"; export TMPDIR=${PWD:h}/tmp; T=$TMPDIR; mkdir -p $T
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust; B=$R/target/release/build; rc=$R/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
L=${PWD:h:h}/r1/tmp/libsky_world.rlib
[[ -f $L ]] || { L=$T/libsky_world.rlib; $rc --edition=2024 -O -Aunused --crate-type rlib --crate-name sky_world /Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/crates/sky-world/src/lib.rs -o $L; }
python3 -B gen.py
a=(--edition=2021 -O -Aunused -Adead_code census.rs -o $T/census --extern sky_world=$L)
a+=(--extern glam=$B/glam/a9b74585eb23c0a3/out/libglam-a9b74585eb23c0a3.rlib --extern flate2=$B/flate2/21e91b89807056fe/out/libflate2-21e91b89807056fe.rlib)
a+=(--extern bytemuck=$B/bytemuck/65172d6a0498580e/out/libbytemuck-65172d6a0498580e.rlib)
for n in bytemuck_derive miniz_oxide adler2 simd-adler32 crc32fast cfg-if; do for d in $B/$n/*/out; do a+=(-L dependency=$d); done; done
$rc $a
(( $# )) || set -- 3.0 7.4 8.8 11.0 14.3 16.3 16.8 17.3
$T/census "$@"
