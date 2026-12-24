#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for step in "$@";do
 case "$step" in
  pre)
    python3 -B - <<'PY'
import ast,pathlib
for f in 'run5 quiet5 stats audit byphase continuous_pairs deferred cross_forward echo_pairs screen-fixed eligibility chronicle'.split():
 p=pathlib.Path('tools')/(f+'.py');ast.parse(p.read_text(),str(p))
print('offline scripts parsed')
PY
    (cd jobs/E2/r4 && shasum -a 256 -c --quiet SHA256SUMS)
    python3 -B jobs/E2/r4/selftest.py |tail -1
    bash jobs/E1/r5/replay.sh offline > logs/planFive.log 2>&1 || { tail -8 logs/planFive.log;exit 1; }
    tail -1 logs/planFive.log;;
  roles)
    python3 -Bu tools/screen-fixed.py > logs/screen-fixed.log 2>&1 || { tail -10 logs/screen-fixed.log; exit 1; }
    tail -1 logs/screen-fixed.log;;
  echo)
    bash tools/comparisons.sh t2x0 t2x1
    python3 -Bu tools/deferred.py 0 1
    python3 -Bu tools/cross_forward.py t2
    python3 -Bu tools/echo_pairs.py;;
  *)exit 1;;
 esac
done
