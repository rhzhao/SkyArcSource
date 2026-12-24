#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
for period in 0 1; do
 for group in a b;do
  bash tools/round2timing.sh "$group" "$period"
  p=t2$group$period
  if [ "$group" = a ];then
    python3 -Bu tools/contrast.py "$p" "${p}up,${p}down" a_R2N:a_R2P a_R2P:a_R2W a_R2W:a_R2C a_R2N:a_R2C a_P1:a_W1
  else
    python3 -Bu tools/contrast.py "$p" "${p}up,${p}down" W0:W1 Wn:Wm Wbn:Wb Wb:Bm W1:B1
  fi
 done
done
