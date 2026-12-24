#!/bin/zsh
# About 8 s. CPU and offline compiler only.
set -euo pipefail
cd "${0:A:h}"; mkdir -p tmp; export TMPDIR="$PWD/tmp"
python3 -B check.py > check.log & a=$!
python3 -B empty.py > empty.log & b=$!
wait $a; wait $b
