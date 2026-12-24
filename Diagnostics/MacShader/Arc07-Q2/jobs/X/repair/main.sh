#!/bin/bash
# bash main.sh <batch>...   controls first, then the audit of the named batches. No compile, no GPU, seconds.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p tmp; export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
[ $# -gt 0 ] || { sed -n 2p "$0"; exit 2; }
python3 -B controls.py
python3 -B proof.py "$@"
