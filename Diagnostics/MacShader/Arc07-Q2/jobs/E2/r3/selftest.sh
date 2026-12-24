#!/bin/bash
# E2/r3 replay. CPU and Python only: no GPU, no cargo, no compiler, no simulator.
# selftest.sh [selftest options], for example: selftest.sh --only '^(text|chain|two|math)-' --no-history
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
[[ "$here" == /Volumes/SkyArcStorage/* ]] || { echo "not on SkyArcStorage: $here" >&2; exit 2; }
if pgrep -f arc07_research231 >/dev/null; then echo "a measured run is active, start this later" >&2; exit 2; fi
( cd "$here" && shasum -a 256 -c SHA256SUMS >&2 )
mkdir -p "$here/tmp"
export TMPDIR="$here/tmp" PYTHONDONTWRITEBYTECODE=1
exec python3 -B "$here/selftest.py" "$@"
