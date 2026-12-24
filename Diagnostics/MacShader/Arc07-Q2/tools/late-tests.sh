#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
phase() {
 local log=$1;shift
 test ! -f "logs/$log.log"
 echo "begin $log $(date +%T)"
 "$@" > "logs/$log.log" 2>&1 || { tail -15 "logs/$log.log";exit 1; }
 echo "end $log $(date +%T)"
}
for job in "$@";do
 case $job in
   motion) bash tools/late2.sh motion
     phase panel python3 -Bu tools/slot.py panelOut bash tools/after-motion.sh;;
   solo) phase solo-timing bash tools/soloA.sh 0 1; bash tools/comparisons.sh t2solo0 t2solo1;;
   split) phase split-timing bash tools/splitC.sh 0 1; bash tools/comparisons.sh t2s0 t2s1;;
   qx|tx|qe|tc) bash tools/late2.sh "$job";;
   *) exit 1;;
 esac
done
