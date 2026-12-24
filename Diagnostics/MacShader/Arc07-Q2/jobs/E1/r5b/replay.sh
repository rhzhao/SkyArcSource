#!/bin/bash
# For the main thread. E1 has not run this file.
#   bash replay.sh offline            Python only: digests, periods, route, self test of frames.py
#   bash replay.sh series seqa0 ...   Python only: every frame of finished series, one after the other
# Not while a timing runs: offline reads all logs, observed.csv files and libraries. series needs its libraries.tsv.
# The backup hosts (host6, x5) stay in ../r4/replay.sh.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
J="$M/jobs/E1/r5b"
/sbin/mount | grep ' on /Volumes/SkyArcStorage (' > /dev/null
mkdir -p "$J/tmp"
export TMPDIR="$J/tmp" PYTHONDONTWRITEBYTECODE=1
(cd "$J" && shasum -a 256 -c --quiet SHA256SUMS)
case "${1:-}" in
offline)
  taskpolicy -b python3 -B "$J/period.py"
  taskpolicy -b python3 -B "$J/frames.py" route
  taskpolicy -b python3 -B "$J/selftest.py";;
series)
  shift
  taskpolicy -b python3 -B "$J/frames.py" "$@";;
*) sed -n 2,7p "$0"; exit 1;;
esac
