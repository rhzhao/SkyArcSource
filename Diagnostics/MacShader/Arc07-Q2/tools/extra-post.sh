#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
k=$1
batches=(rep"$k"0 rep"$k"1)
case $k in
 a) args=(a_R2N:a_R2C a_R2W:a_R2C a_W1:a_R2C a_R2N:a_R2W)
    python3 -Bu tools/share.py "${batches[@]}";;
 x) args=(XB:XD XD:X1 XB:X1)
    bash jobs/X/repair/main.sh "${batches[@]}";;
 *) exit 1;;
esac
for q in "${batches[@]}";do python3 -Bu tools/within.py "$q" "${args[@]}";done
bash jobs/E1/extra/replay.sh series "${batches[@]}"
python3 -Bu tools/screen-fixed.py "${batches[@]}"
python3 -Bu tools/bridge.py rep"$k"
python3 -Bu tools/byphase.py "${batches[@]}"
cp analysis/phase-checks.csv "analysis/phase-rep$k.csv"
