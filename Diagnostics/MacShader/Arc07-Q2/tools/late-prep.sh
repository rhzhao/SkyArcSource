#!/bin/bash
# One exclusive Mac slot at a time. The two independent offline jobs can fail separately.
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
x=0;e=0
bash tools/readyX.sh || x=$?
echo "X exit $x $(date +%T)"
bash tools/checkFinal.sh || e=$?
echo "E exit $e $(date +%T)"
((x==0 && e==0))
