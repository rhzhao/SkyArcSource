#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p tmp
source env.sh
python3 -B pin.py
for name in unit indirect; do
  rustc --edition 2021 --test "$name.rs" -o "$TMPDIR/$name-tests"
  "$TMPDIR/$name-tests" | sed -E 's/; finished in [^ ]+$//'
done
for name in test_host test_joint test_page callbacks test_shaders static_check test_aborts test_witness test_mirror test_patch test_lifecycle test_proof test_receipt; do
  echo "$name"
  python3 -B "$name.py" 2>&1 | sed -E 's/; finished in [^ ]+$//;s/^(Ran [0-9]+ tests) in [^ ]+$/\1/'
done
python3 -B pin.py
