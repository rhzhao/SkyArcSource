#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
export TMPDIR="$PWD/tmp"
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
shasum -a 256 -c handoff.sha256
python3 -B inspect_data.py check
python3 -B tiny.py | cmp - tiny.json
python3 -B proof.py --check
python3 -B coverage.py --check
python3 -B payload.py --check
python3 -B exception.py --check
