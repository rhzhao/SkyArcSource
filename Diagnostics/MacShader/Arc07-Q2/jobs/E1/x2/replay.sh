#!/bin/bash
# MAIN THREAD ONLY, in its compile slot. No GPU. Takes no arguments: work/x2 -> work/x4, archive/x04.
# work/x2 must already exist: a copy of work/x1fix after jobs/X/r2/apply.py.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
J="$M/jobs/E1/x2"
test $# -eq 0
(cd "$J" && shasum -a 256 -c --quiet SHA256SUMS)
test -d "$M/work/x2"
test ! -e "$M/work/x4"
test ! -e "$M/archive/x04"
mkdir -p "$J/tmp"
export TMPDIR="$J/tmp"
python3 -B "$J/offline.py"
python3 -B "$J/cputest.py"
cp -cR "$M/work/x2" "$M/work/x4"
python3 -B "$J/apply.py" "$M/work/x4"
bash "$M/tools/build.sh" x4 x04
cd "$M/work/x4"
"$M/archive/x04" sequence_gate --nocapture | grep '1 passed; 0 failed'
"$M/archive/x04" xresolve231_cases --nocapture | grep '4 passed; 0 failed'
python3 -B "$J/refuse.py" "$M/archive/x04" "$M/work/x4"
echo "ready x04 from x2"
