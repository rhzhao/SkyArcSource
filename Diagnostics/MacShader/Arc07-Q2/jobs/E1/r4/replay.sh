#!/bin/bash
# For the main thread. E1 has not run this file.
#   bash replay.sh offline            Python only: digests, periods, route, self test of frames.py
#   bash replay.sh series seqa0 ...   Python only: every frame of finished series, one after the other
#   bash replay.sh host6              BACKUP, compile slot: host5 -> host6, archive/native06
#   bash replay.sh x5                 BACKUP, compile slot: x4 -> x5, archive/x05
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
J="$M/jobs/E1/r4"
/sbin/mount | grep ' on /Volumes/SkyArcStorage (' > /dev/null
mkdir -p "$J/tmp"
export TMPDIR="$J/tmp" PYTHONDONTWRITEBYTECODE=1
(cd "$J" && shasum -a 256 -c --quiet SHA256SUMS)
fresh() { test -d "$M/work/$1" && test ! -e "$M/work/$2" && test ! -e "$M/archive/$3" || { echo "need work/$1, and no work/$2 or archive/$3"; exit 1; }; }
case "${1:-}" in
offline)
  taskpolicy -b python3 -B "$J/period.py"
  taskpolicy -b python3 -B "$J/frames.py" route
  taskpolicy -b python3 -B "$J/selftest.py";;
series)
  shift
  taskpolicy -b python3 -B "$J/frames.py" "$@";;
host6)
  fresh host5 host6 native06
  python3 -B "$J/backup/apply.py" "$M/work/host5" --check
  cp -cR "$M/work/host5" "$M/work/host6"
  python3 -B "$J/backup/apply.py" "$M/work/host6"
  bash "$M/tools/build.sh" host6 native06
  cd "$M/work/host6"
  "$M/archive/native06" mac_ | grep '^test result: ok'
  MAC_LINEAGE="$M/jobs/E1/r3/chain.tsv" "$M/archive/native06" mac_chain_files --ignored --nocapture 2>&1 | grep 'MAC_CHAIN_OK,'
  python3 -B "$J/backup/negative.py" "$M/archive/native06" "$M/work/host6"
  echo "GPU slot next: python3 -B $J/backup/negative.py $M/archive/native06 $M/work/host6 --device";;
x5)
  fresh x4 x5 x05
  python3 -B "$J/backup/apply.py" "$M/work/x4" --check
  cp -cR "$M/work/x4" "$M/work/x5"
  python3 -B "$J/backup/apply.py" "$M/work/x5"
  bash "$M/tools/build.sh" x5 x05
  cd "$M/work/x5"
  "$M/archive/x05" sequence_gate | grep '^test result: ok. 1 passed'
  python3 -B "$M/jobs/E1/x2/refuse.py" "$M/archive/x05" "$M/work/x5";;
*) sed -n 2,7p "$0"; exit 1;;
esac
