#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
function execute_one() {
 local nm=$1;shift
 if python3 -Bu tools/slot.py "$nm" "$@" >logs/"$nm".log 2>&1;then echo "pass $nm";else echo "fail $nm";fi
 tail -3 logs/"$nm".log|cut -c1-240
}
function checker_ok(){
 grep -q '"code": 0' logs/building-"$1".json
}
bash tools/ctrl2.sh C D seal E
if checker_ok reFinal && grep -q '455 cases, 0 wrong' logs/reFinal.log;then bash tools/ctrl2.sh audit;fi
execute_one reXr bash jobs/X/fix2/main.sh resolve
execute_one reXf bash jobs/X/fix2/main.sh forward
if checker_ok reXr;then bash tools/ctrl2.sh host;fi
