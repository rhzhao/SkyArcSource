#!/bin/zsh
set -euo pipefail
cd -- "${0:A:h}"
export TMPDIR="$PWD/tmp" CLANG_MODULE_CACHE_PATH="$PWD/tmp/clang" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR"
tool=/Volumes/SkyArcStorage/Library/SkyArc/Rust
compiler=$tool/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
glam=$tool/target/release/build/glam/a9b74585eb23c0a3/out/libglam-a9b74585eb23c0a3.rlib
[[ "$(shasum -a 256 "$glam" | cut -d ' ' -f 1)" == 431db5487ab64c8611e1dad351884ccd0e8e0fe764554fe30c5357b67a9d308a ]]
[[ "$(shasum -a 256 ../../A/r1/admit.rs | cut -d ' ' -f 1)" == f9265bc80961f8d82e9513762df91955a1df63cf6a55131aab47e45d5a685fec ]]
if [[ -f inputs.sha256 ]]; then
    shasum -a 256 -c inputs.sha256 > "$TMPDIR/inputs-check.log"
fi
"$compiler" --version
"$compiler" --edition=2021 --test -O classify.rs -o tmp/check
tmp/check --test-threads=1 | tee check.log
"$compiler" --edition=2021 --extern glam="$glam" -O replay.rs -o tmp/replay
python3 -B unpack.py | tmp/replay > replay.csv
python3 -B analyze.py
