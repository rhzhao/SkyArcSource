#!/bin/bash
set -eu
cd "$K";export SKYARC_MOBILE_BUDGET=1
for k in "$@";do
 v=$D/jobs/DYN/out/$k
 test ! -e "$v"
 unset SKYARC_DYN_SIZE SKYARC_RASTER
 case "$k" in q2*) export SKYARC_DYN_SIZE=q2;;raster*) export SKYARC_RASTER=1;;esac
 export SKYARC_DYN_OUT="$v" SKYARC_DYN_OVERLAP=1 SKYARC_DYN_TWICE=1
 exe="${EXE:-dyn2}"
 echo "$k $exe"
 if [[ "$k" == *move* ]];then export SKYARC_DYN_CASES=move;else unset SKYARC_DYN_CASES;fi
 python3 -B serial.py "$D/bin/$exe" apple::scene::dyn_world::rebuild::dyn_world_rebuild --ignored --nocapture --exact --test-threads=1 > "$D/jobs/DYN/$k.log" 2>&1 || { tail -12 "$D/jobs/DYN/$k.log";test -f "$v/failures.txt"; }
 tail -2 "$D/jobs/DYN/$k.log"
done
