#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
cmp jobs/E2/fix/verify.py jobs/E2/final/verify.py
bash tools/ctrl2.sh E
grep -q '"code": 0' logs/building-reFinal.json
grep -q '455 cases, 0 wrong' logs/reFinal.log
bash tools/ctrl2.sh audit
grep -q '"code": 0' logs/building-counterfix.json
