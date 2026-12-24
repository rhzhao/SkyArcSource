#!/bin/bash
# Continue non-overlapping CPU checks even if a separate group's assertion fails.
set -uo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
bad=0
function check_one_component() {
 local tag=$1;shift
 if python3 -Bu tools/slot.py "$tag" "$@" >"logs/$tag.log" 2>&1; then echo "ok $tag";else echo "rejected $tag";bad=1;fi
 tail -5 "logs/$tag.log"
}
check_one_component b2controls zsh jobs/B/r2/check.sh
check_one_component e2controls bash jobs/E2/r2/main.sh
check_one_component cdcontrols bash tools/checkcd.sh
if grep -q '134 cases, 0 wrong' logs/e2controls.log; then
 check_one_component r1controls bash tools/countercheck.sh
fi
exit $bad
