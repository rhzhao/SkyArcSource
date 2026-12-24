#!/bin/zsh
# CPU only, about 35 s. Reads frozen inputs, writes this folder only.
set -euo pipefail
cd "${0:A:h}"; mkdir -p tmp; export TMPDIR="$PWD/tmp"
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
python3 -B replay.py > tmp/replay.log
python3 -B proof.py > tmp/proof.log & a=$!
python3 -B visible31.py > tmp/visible.log 2>&1 & b=$!
{ $R --edition=2021 -O gate.rs -o tmp/gate; tmp/gate tmp/materials.bin > gate.log; } & c=$!
wait $a; wait $b; wait $c
tail -1 gate.log
