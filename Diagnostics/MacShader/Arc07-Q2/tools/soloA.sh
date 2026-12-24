#!/bin/bash
# Only execute when main three-way path shows a net signal. Keep same 19 held-out poses.
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
grep -q '"code": 0' logs/building-abfix.json
for p in "$@";do
 [[ $p == 0 || $p == 1 ]] || exit 2
 bash tools/read.sh "q2solo$p" "$p" native03 F a_R2H a_R2O a_R2G a_R2C a_W1 F
 tag=t2solo$p
 bash tools/timing.sh "$tag" "$p" native03 F F a_R2H a_R2O a_R2G F a_R2C a_W1 a_R2W F
 python3 -Bu tools/contrast.py "$tag" "${tag}up,${tag}down" a_R2W:a_R2C a_W1:a_R2C a_R2H:a_R2C a_R2G:a_R2C
done
