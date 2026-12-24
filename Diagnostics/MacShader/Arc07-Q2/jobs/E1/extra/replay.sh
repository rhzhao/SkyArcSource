#!/bin/bash
# For the main thread. E1 has not run this file.
#   bash replay.sh offline              made-up batches and refusals only, needs no run of the additional batches
#   bash replay.sh series repa0 ...     finished additional batches, one after the other
# Not while a timing runs. Python only. Deletes nothing outside its own made-up files, changes no evidence.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
J="$M/jobs/E1/extra"
/sbin/mount | grep ' on /Volumes/SkyArcStorage (' > /dev/null
mkdir -p "$J/tmp"
export TMPDIR="$J/tmp" PYTHONDONTWRITEBYTECODE=1
(cd "$J" && shasum -a 256 -c --quiet SHA256SUMS)
(cd "$M/jobs/E1/r5b" && shasum -a 256 -c --quiet SHA256SUMS)
case "${1:-}" in
offline) taskpolicy -b python3 -B "$J/selftest.py";;
series)
  shift
  taskpolicy -b python3 -B "$J/extra_check.py" "$@";;
*) sed -n 2,5p "$0"; exit 1;;
esac
