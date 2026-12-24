#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for p in "$@";do
  name=seqhelper$p
  test ! -f "logs/$name.log"
  echo "begin $name $(date +%T)"
  bash tools/seq.sh "$name" "$p" native03 211 610 time F F C2helpn F C2help F C2help F C2helpn F F >"logs/$name.log" 2>&1 || { tail -12 "logs/$name.log";exit 1; }
  python3 -Bu tools/continuous_pairs.py "$name"
  python3 -Bu tools/within.py "$name" C2helpn:C2help
done
