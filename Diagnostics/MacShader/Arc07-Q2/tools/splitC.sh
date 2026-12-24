#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for gate in reC cdSeal; do grep -q '"code": 0' logs/building-"$gate".json; done
for p in "$@"; do
  [[ $p == 0 || $p == 1 ]] || exit 2
  bash tools/read.sh "q2s$p" "$p" native03 F C2skyn C2sky C2trimn C2trim C2walln C2wall C2sean C2sea F
  tag=t2s$p
  bash tools/timing.sh "$tag" "$p" native03 F F C2skyn C2sky C2trimn C2trim F C2walln C2wall C2sean C2sea F
  python3 -Bu tools/contrast.py "$tag" "${tag}up,${tag}down" C2skyn:C2sky C2trimn:C2trim C2walln:C2wall C2sean:C2sea
done
