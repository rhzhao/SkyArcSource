#!/bin/bash
# E2/x replay. CPU and Python only: no GPU, no cargo, no compiler, no simulator.
# main.sh [selftest options], for example: main.sh --only '^(x3|taps|shade|xseq)-' --no-history
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
[[ "$here" == /Volumes/SkyArcStorage/* ]] || { echo "not on SkyArcStorage: $here" >&2; exit 2; }
( cd "$here" && shasum -a 256 -c SHA256SUMS >&2 )
mkdir -p "$here/tmp"
export TMPDIR="$here/tmp" PYTHONDONTWRITEBYTECODE=1
exec python3 -B "$here/selftest.py" "$@"
