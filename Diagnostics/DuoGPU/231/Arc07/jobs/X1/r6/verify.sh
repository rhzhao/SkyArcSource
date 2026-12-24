#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp" VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
shasum -a 256 -c initial.sha256
python3 -B selftest.py --check
case "${1:---full}" in
    --full) python3 -B capture.py --check ;;
    --sample) ;;
    *) exit 2 ;;
esac
python3 -B solve.py --check
