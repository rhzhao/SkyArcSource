#!/bin/bash
set -eu
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp" VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
bash verify.sh "${1:---full}"
python3 -B audit.py --check
python3 -B summarize.py --check
