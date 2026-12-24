#!/bin/bash
set -euo pipefail
cd "$K"
export EXE=glass3 G02_SRC=$D/kernels/v3/bench.metal
for q in 1 2; do
 for p in 1 0;do
  for key in A Capture02;do
   x="$D/nora/$key-$p-$q-photo-mrt31"
   if [[ ! -f $x/ok ]];then
    flag=mrt
    if [[ $key = A ]];then unset G02_MODE;else export G02_MODE=$flag;fi
    DIAG_FRAMES=186,200,215,258,273,287,429,444,458,489,504,518,534,549,563,588,603,617 DIAG_SETTLE=1 python3 -B serial.py python3 -B nora.py "$key:$p:$q:photo:mrt31"
   fi
  done
  python3 -B serial.py python3 -B pixel31.py nora mrt-p${p}q$q A-$p-$q-photo-mrt31 Capture02-$p-$q-photo-mrt31
 done
 if [[ ! -f $D/survey/A-Capture02-$q-photo-mrt31/ok ]];then
  G02_MODE=survey4 python3 -B serial.py python3 -B survey.py "A:Capture02:$q:photo:27,21,20,14,28,6,7,13:mrt31"
 fi
done
