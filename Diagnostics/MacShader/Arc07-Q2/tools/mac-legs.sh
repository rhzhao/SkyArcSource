#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for group in "$@";do
  name="leg${group}"
  [[ "$group" =~ ^(isolated|x|a|xi|b|c|d|wide|help)$ ]]
  test ! -f "logs/$name.log"
  echo "start $group $(date +%T)"
  case $group in
   isolated) :;;
   help) bash tools/helper-bracket.sh 0 1;;
   *) bash tools/screen-series.sh "$group";;
  esac
  python3 -Bu tools/slot.py "$name" bash tools/end-leg.sh "$group" > "logs/$name.log" 2>&1 || { tail -14 "logs/$name.log";exit 1; }
  tail -4 "logs/$name.log"
  echo "done $group $(date +%T)"
done
