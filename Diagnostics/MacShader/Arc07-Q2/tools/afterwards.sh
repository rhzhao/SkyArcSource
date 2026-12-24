#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for task in "$@";do
 echo "start $task $(date +%T)"
 case "$task" in
  paired) python3 -Bu tools/slot.py seqPair bash tools/final-mac-checks.sh paired;;
  cross) bash tools/more-guards.sh xproof;;
  repa) bash tools/extra-leg.sh a;;
  repx) bash tools/extra-leg.sh x;;
  xpicture) bash tools/more-x-read.sh xold{0,1} xlake{0,1} xeast{0,1} xlast{0,1};;
  xlabels) python3 -Bu tools/slot.py extraImages bash tools/x-motion-proof.sh;;
  phase) python3 -Bu tools/slot.py phaseAll bash -c "bash tools/check-tail.sh && python3 -B tools/xregions.py && python3 -B tools/persistence.py";;
  math) bash tools/mac-math-checks.sh build clamp fail dusk day && python3 -B tools/math-review.py || exit 1;;
  verify) python3 -Bu tools/slot.py verifyAfter bash tools/final-mac-checks.sh verify slots compare;;
  roles) python3 -Bu tools/slot.py rolesDone bash -c "python3 -B tools/role-sheet.py final && python3 -B tools/label-roundtrip.py && python3 -B tools/mac-quality-summary.py && python3 -B tools/episode.py";;
  *) exit 2;;
 esac
 echo "done $task $(date +%T)"
done
