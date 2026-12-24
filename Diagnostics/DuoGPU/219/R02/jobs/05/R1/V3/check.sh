#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02
export RUSTUP_HOME=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup
export PATH="$RUSTUP_HOME/toolchains/stable-aarch64-apple-darwin/bin:$PATH"
rustc -V
rustfmt --check --edition 2021 v3.rs v3_vb.rs
for name in v3_core indirect; do
  rustc --edition 2021 --test "$name.rs" -o "$TMPDIR/$name-tests"
  "$TMPDIR/$name-tests"
done
python3 -B static_check.py --vb
python3 -B test_proof.py
python3 -B test_receipt.py
