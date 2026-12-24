#!/bin/bash
set -eu
cd "$K"
export EXE=tile04
for p in 1 0; do
 for hz in free 30;do
  unset TILE04_PACE_HZ
  if [[ $hz != free ]];then export TILE04_PACE_HZ=30;fi
  for i in 0 1 2 3;do
    unset TILE04_OUT
    if [[ $i = 1 || $i = 2 ]];then export TILE04_OUT=1;fi
    python3 -B serial.py python3 -B nora.py A:$p:1:stream:tile${hz}_$i
  done
  python3 -B TILE04/analyze.py "$D/jobs/TILE04/observe${hz}_$p" "$D/nora/A-$p-1-stream-tile${hz}_1" "$D/nora/A-$p-1-stream-tile${hz}_2"
 done
done
