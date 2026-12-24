#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
export TMPDIR="$PWD/tmp"
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
shasum -a 256 -c handoff.sha256
python3 -B verify_local.py | cmp - controls.json
echo "Independent scalar coverage and negative controls OK"
for entry in inputs same analyze envelope stress
do
    python3 -B "$entry.py" --check > /dev/null
    echo "$entry OK"
done
