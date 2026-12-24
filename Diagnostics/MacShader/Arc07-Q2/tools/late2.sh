#!/bin/bash
# Inline serial schedule. Stop any branch for failed or missing offline controls.
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
function need_stage() {
 for name in "$@";do
  grep -q '"code": 0' logs/building-"$name".json || { echo "control not ready $name";return 1; }
 done
}
function one_block() {
 local tag="$1"; shift
 test ! -f logs/"$tag".log
 echo "begin $tag $(date +%T)"
 "$@" > logs/"$tag".log 2>&1 || { tail -10 logs/"$tag".log;exit 1; }
 echo "end $tag $(date +%T)"
}
for k in "$@";do
 case $k in
 tam) need_stage abfix;one_block ab-timing bash tools/t2ab.sh;;
 qe) need_stage abfix;one_block bind-compare bash tools/edelay.sh;;
 qc) need_stage reC reD cdSeal;one_block cd-images bash tools/q2cd.sh;;
 tc) need_stage reC reD cdSeal;one_block cd-timing bash tools/t2cd.sh;;
 qx) need_stage airRecheck skyResolve skyForward xBuild;one_block x-images bash tools/xtable.sh;;
 tx) need_stage airRecheck skyResolve skyForward xBuild;one_block x-timing bash tools/xtime.sh;;
 motion) need_stage reC reD cdSeal airRecheck skyResolve skyForward xBuild;one_block motion-images bash tools/motion.sh;;
 *) exit 2;;
 esac
done
