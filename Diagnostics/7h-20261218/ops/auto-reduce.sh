#!/bin/bash
# Local off-device data only. Never query or wake a phone.
set -u
function evaluate_records() {
    local n=$1 cut=$2 end=$3
    local t=$(( end - $(date +%s) ))
    if ((t>0));then sleep "$t";fi
    bash "$H/ops/series.sh" "$n" base --upto "$cut" || echo "$n base failed"
    if grep -qE "Fly$((cut+1)) " "$H/ops/$n.jobs";then
       bash "$H/ops/series.sh" "$n" extra --start $((cut+1)) || echo "$n extra failed"
    fi
}
evaluate_records night 6 1797594183
evaluate_records sh1 6 1797597183
evaluate_records sh2 6 1797600183
evaluate_records sh3 6 1797603183
evaluate_records cache 6 1797605283
evaluate_records land 6 1797607383
evaluate_records final 3 1797607983
