#!/bin/zsh
set -euo pipefail
cd -- "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/tmp"
mkdir -p "$TMPDIR"
shasum -a 256 -c parents.sha256
shasum -a 256 -c wiring.sha256
shasum -a 256 -c comparators.sha256
python3 -B verify_delta.py
python3 -B verify.py
python3 -B verify_r7.py
