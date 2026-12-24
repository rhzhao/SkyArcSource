#!/bin/bash
set -eu
cd "$K"
export EXE=ticket1
for p in 1 0; do
 for hz in 30 free; do
  unset TILE04_PACE_HZ
  if [[ $hz != free ]];then export TILE04_PACE_HZ=30;fi
  for i in 0 1 2 3; do
    unset O04_OUT
    export TILE04_OUT=1
    if [[ $i = 1 || $i = 2 ]];then export O04_OUT=1;fi
    [[ -e "$D/nora/A-$p-1-stream-re${hz}_$i/ok" ]] || python3 -B serial.py python3 -B nora.py A:$p:1:stream:re${hz}_$i
  done
  python3 -B O04/ledger.py "$D/jobs/O04/actual${hz}_$p" "$D/nora/A-$p-1-stream-re${hz}_1" "$D/nora/A-$p-1-stream-re${hz}_2"
 done
done
