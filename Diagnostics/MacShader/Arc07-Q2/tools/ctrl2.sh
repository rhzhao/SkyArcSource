#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
function run_check() {
 local name=$1
 shift
 if python3 -Bu tools/slot.py "$name" "$@" >logs/"$name".log 2>&1;then echo "pass $name"; else echo "fail $name";fi
 tail -5 logs/"$name".log
}
if [ "$#" -eq 0 ];then exit 1;fi
for k in "$@";do
 case $k in
 C) run_check reC zsh jobs/C/fix/run.sh;;
 E) run_check reFinal bash jobs/E2/final/main.sh;;
 D) run_check reD bash jobs/D/fix/check.sh;;
 seal) run_check cdSeal bash tools/lineageCD.sh;;
 X) run_check reX bash jobs/X/fix2/main.sh;;
 host) run_check xBuild bash tools/x2-host.sh;;
 audit) run_check counterfix bash tools/counterfix.sh;;
 *) exit 1;;
 esac
done
