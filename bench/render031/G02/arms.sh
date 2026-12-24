#!/bin/bash
set -euo pipefail
cd "$K"
export EXE=glass3
function arm() {
 local data=$1 tag=$2;shift 2
 for m in "$@"; do
   local i=$(printf %02d "$((ix+1))")
   ix=$((ix+1))
   local path="$D/nora/Capture02-${data//:/-}-${tag}${i}${m}"
   if [[ ! -f "$path/ok" ]];then bash G02/trial.sh "$m" "${tag}${i}${m}" "$data";fi
   if [[ $m == q* ]]; then test -s "$path/q03_timing.csv" && test ! -f "$path/q03_error.txt" || exit 1; fi
 done
}
ix=0
case "$1" in
 queue)
 export G02_SRC="$D/kernels/v3/queue.metal"
 arm 1:1:time q0 q_empty q_A q_A q_empty
 for z in 1 2 3;do
    if [[ $z == 2 ]];then arm 1:1:time q$z q_C q_B q_Ap q_A q_A q_Ap q_B q_C;else arm 1:1:time q$z q_A q_Ap q_B q_C q_C q_B q_Ap q_A;fi
 done
 arm 0:1:time qday q_all q_C q_B q_Ap q_A q_A q_Ap q_B q_C
 ;;
 check)
 export G02_SRC="$D/kernels/v3/bench.metal"
 for spec in 0:1:time 1:2:time 0:2:time; do
  arm "$spec" validate survey4 audit4 audit8 repeat4 repeat8
 done
 ;;
esac
