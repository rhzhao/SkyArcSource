#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
arm=$1
if [[ "$arm" = isolated ]];then
  bash jobs/E1/r5b/replay.sh offline >logs/preflight5b.log 2>&1 || { tail -9 logs/preflight5b.log;exit 1; }
  tail -2 logs/preflight5b.log
  python3 -Bu tools/screen-fixed.py t2isolated{0,1}{up,down}
  python3 -Bu tools/bridge.py "$arm"
  exit
fi
batches=(seq${arm}0 seq${arm}1)
bash tools/comparisons.sh "${batches[@]}"
bash jobs/E1/r5b/replay.sh series "${batches[@]}"
python3 -Bu tools/screen-fixed.py "${batches[@]}"
python3 -Bu tools/bridge.py "$arm"
if [[ "$arm" = a ]];then python3 -B tools/share.py seqa0 seqa1;fi
if [[ "$arm" = xi ]];then python3 -B tools/cross_forward.py seq;fi
python3 -Bu tools/byphase.py "${batches[@]}"
cp analysis/phase-checks.csv "analysis/phase-$arm.csv"
