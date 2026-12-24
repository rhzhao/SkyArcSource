#!/bin/zsh
set -euo pipefail
cd -- "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/tmp"
mkdir -p "$TMPDIR"
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02
export FMT="$(cat "$D/baseline/src218/.local/rust-home")/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustfmt"
shasum -a 256 -c wiring.sha256
shasum -a 256 -c parents.sha256
python3 -B verify.py
