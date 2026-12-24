#!/bin/bash
set -euo pipefail
cd "$K"
export EXE=${EXE:-dynisoA} SS07=1 SS07_AUDIT=1 SS07_WINNERS=1
if [[ $1 == desk ]];then export MAC_FULL=1;fi
key=${2:-Vs2audit};tag=${3:-mrtobs1}
function one {
 local x=$1 y=$2
 shift 2
 if [[ ! -e "$y/ok" ]];then
  python3 -B serial.py python3 -B "$x.py" "$@" || { if grep -q 'invalid certificate' "$y/log";then touch "$D/NO_SUN_SKIP";fi;exit 1; }
 fi
 python3 -B SS07/reconcile31.py "$y"
}
for k in 11 01 12 02;do
 p=${k:0:1};q=${k:1}
 if [[ $q == 1 ]];then export DIAG_SPATIAL=1;else unset DIAG_SPATIAL;fi
 one nora "$D/nora/$key-$p-$q-time-$tag" "$key:$p:$q:time:$tag"
done
for q in 1 2;do
 if [[ $q == 1 ]];then export DIAG_SPATIAL=1;else unset DIAG_SPATIAL;fi
 one survey "$D/survey/$key-$key-$q-photo-$tag" "$key:$key:$q:photo:all:$tag"
done
