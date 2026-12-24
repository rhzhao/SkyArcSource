#!/bin/bash
set -eu
cd "$K"
if [[ $1 == depth ]];then
 export EXE=depth2 DEPTH05=observe+check+all
 root=occdepth2
else
 export EXE=occView2 OCCMODE=observe OCCTERRAIN=observe
 root=occaudit2
fi
if [[ ! -e $D/bin/$EXE ]];then
 python3 -B serial.py bash build.sh $EXE $root > "$D/logs/build-${EXE}.txt" 2>&1
fi
tag=${2:-positive2}
for leg in 11 01 12 02;do
 p=${leg:0:1};q=${leg:1:1};spec=A:$p:$q:time:${1}$tag
 path=$D/nora/${spec//:/-}
 if [[ ! -f $path/ok ]];then python3 -B serial.py python3 -B nora.py "$spec";fi
 python3 -B O05/accept05.py "$1" "$path" > "$path/independent-check.json" || { head -24 "$path/independent-check.json";exit 1; }
 head -6 "$path/independent-check.json"
done
