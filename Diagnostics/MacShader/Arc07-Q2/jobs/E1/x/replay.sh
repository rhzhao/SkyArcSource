#!/bin/bash
# MAIN THREAD ONLY, in its compile slot. No GPU.
# replay.sh x1fix x3 x03                                  from the frozen x1fix
# replay.sh x2 x4 x04 <review.rs sha256> <scene.rs sha256>  from a later, frozen X host
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
J="$M/jobs/E1/x"
from=$1; to=$2; tag=$3; shift 3
export TMPDIR="$J/tmp"
(cd "$J" && shasum -a 256 -c --quiet SHA256SUMS)
test ! -e "$M/work/$to"
test ! -e "$M/archive/$tag"
python3 -B "$J/offline.py"
python3 -B "$J/cputest.py"
cp -cR "$M/work/$from" "$M/work/$to"
if [ $# -eq 0 ]; then python3 -B "$J/apply.py" "$M/work/$to"; else python3 -B "$J/apply.py" "$M/work/$to" --x2 "$1" "$2"; fi
"$M/tools/build.sh" "$to" "$tag"
cd "$M/work/$to"
"$M/archive/$tag" sequence_gate --nocapture | grep '1 passed; 0 failed'
"$M/archive/$tag" xresolve231 --nocapture | grep '0 failed'
python3 -B "$J/refuse.py" "$M/archive/$tag" "$M/work/$to"
echo "ready $tag from $from"
