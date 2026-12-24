#!/bin/bash
set -euo pipefail
cd "$K"
export EXE=glass4 G02_TIMER=1 G02_SRC="$D/kernels/v3/bounds.metal" G02_BOUNDS=1
function measure(){
 local t=$1 s=$2;shift 2
 local j=0
 for m in "$@";do
    j=$((j+1))
    local name="cert${t}_${j}_${m}"
    local path="$D/nora/Capture02-${s//:/-}-$name"
    [[ -f "$path/ok" ]] || bash G02/trial.sh "$m" "$name" "$s"
    if [[ $m != mrt ]];then test "$(wc -l < "$path/cost02.csv")" -eq 691;fi
 done
}
measure base 1:1:time mrt empty4 direct4 direct4 empty4 mrt
measure form 1:1:time organize4 organize8 prove4 prove8 prove8 prove4 organize8 organize4
# V3 safety rejection. No hybrid trial.
