#!/bin/zsh
# About 12 s, CPU only. Reads ../constants/air and maclab images, writes this folder.
set -euo pipefail
cd "${0:A:h}"; mkdir -p tmp; TMPDIR="$PWD/tmp" python3 -B check.py > check.log
