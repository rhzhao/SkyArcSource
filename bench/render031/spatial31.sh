#!/bin/bash
set -euo pipefail
cd "$K"
export EXE=fx1 DIAG_SPATIAL=1
for p in 1 0 2 3;do
 export DIAG_FRAMES=186,200,215,258,273,287,429,444,458,489,504,518,534,549,563,588,603,617
 for k in A B;do
  x=$D/nora/$k-$p-1-photo-output1
  if [[ ! -f $x/ok ]];then DIAG_SETTLE=1 python3 -B serial.py python3 -B nora.py "$k:$p:1:photo:output1";fi
  grep 'Mac spatial active=true' "$x/log"
 done
 unset DIAG_FRAMES
 python3 -B serial.py python3 -B pixel31.py nora noraFx$p A-$p-1-photo-output1 B-$p-1-photo-output1
 for seq in ABBA BAAB;do
  key=fx${p}${seq}
  python3 -B serial.py env EXCLUSIVE217=1 CAL=1 python3 -B block.py "fx${p}same:A:A:$p:1:time:$seq" "fx${p}cross:A:B:$p:1:time:$seq" > "$D/logs/$key" 2>&1
 done
done
