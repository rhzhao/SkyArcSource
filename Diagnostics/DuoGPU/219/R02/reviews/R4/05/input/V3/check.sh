#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p tmp
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02
export RUSTUP_HOME=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup
export PATH="$RUSTUP_HOME/toolchains/stable-aarch64-apple-darwin/bin:$PATH"
python3 -B pin.py
rustc -V
rustfmt --check --edition 2021 v3.rs v3_vb.rs v3_merge.rs v3_close.rs mirror/mod.rs
for name in unit indirect; do
  rustc --edition 2021 --test "$name.rs" -o "$TMPDIR/$name-tests"
  "$TMPDIR/$name-tests"
done
python3 -B test_shaders.py
python3 -B static_check.py --vb
python3 -B test_handoff.py
python3 -B test_witness.py
python3 -B test_mirror.py
python3 -B history.py
python3 -B test_patch.py
python3 -B test_lifecycle.py
python3 -B test_proof.py
python3 -B test_receipt.py
python3 -B mirror/poses.py
python3 -B pin.py
