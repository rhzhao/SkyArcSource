#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
run_checked() {
 local name="$1"; shift
 test ! -e logs/building-"$name".json
 echo "begin $name $(date +%T)"
 python3 -Bu tools/slot.py "$name" "$@" > logs/"$name".log 2>&1 || { tail -18 logs/"$name".log; exit 1; }
 grep -q '"code": 0' logs/building-"$name".json
 tail -3 logs/"$name".log
}
grep -qx 'air forward ok' logs/reXf.log
grep -qx 'air resolve ok' logs/reXr.log
run_checked airRecheck bash jobs/X/fix2/main.sh recorded
run_checked skyResolve bash jobs/X/sky/main.sh resolve
run_checked skyForward bash jobs/X/sky/main.sh forward
run_checked xBuild bash tools/x2-host.sh
