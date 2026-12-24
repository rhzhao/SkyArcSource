#!/bin/zsh
# Offline CPU census. Usage: ./census.sh t1 t2 ... (seconds on the Nora clock)
set -e
cd "${0:A:h}"; export TMPDIR=$PWD/tmp
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust; B=$R/target/release/build
a=(--edition=2021 -O -Aunused -Adead_code census.rs -o tmp/census)
a+=(--extern glam=$B/glam/a9b74585eb23c0a3/out/libglam-a9b74585eb23c0a3.rlib)
a+=(--extern flate2=$B/flate2/21e91b89807056fe/out/libflate2-21e91b89807056fe.rlib)
a+=(--extern bytemuck=$B/bytemuck/65172d6a0498580e/out/libbytemuck-65172d6a0498580e.rlib)
for n in bytemuck_derive miniz_oxide adler2 simd-adler32 crc32fast cfg-if; do for d in $B/$n/*/out; do a+=(-L dependency=$d); done; done
[[ tmp/census -nt census.rs ]] || $R/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc $a
tmp/census "$@"
