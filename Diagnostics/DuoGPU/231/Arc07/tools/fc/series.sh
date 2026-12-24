#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07
export SKYARC_MOBILE_BUDGET=1 SKYARC_WARM=1 SKYARC_REPS=1 SKYARC_READ=1 SKYARC_PERIOD=0 SKYARC_POINTS=211,325,490,565,610
for row in 'a F COPY TRUE FC' 'b COPY FC F TRUE' 'c TRUE F FC COPY' 'd FC TRUE COPY F'; do
 set -- $row; grp=$1; shift
 for ctl do
   gate=P1B; if [[ $ctl = F ]];then gate=F;fi
   tag=r3$grp-$(echo "$ctl"|tr A-Z a-z)
   test ! -e maclab/"$tag"; test ! -e logs/"$tag".log
   SKYARC_LAB_GATE=$gate SKYARC_CONTROL=$ctl bash tools/fc/run.sh "$tag" >logs/"$tag".log 2>&1 || { tail -14 logs/"$tag".log|cut -c1-180;exit 4; }
   echo "$tag" $(grep -c LAB_ROUTE logs/"$tag".log) $(grep -o 'LAB_LINK,.*' logs/"$tag".log||true)
 done
done
