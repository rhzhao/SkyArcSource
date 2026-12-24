#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
python3 -Bu tools/slot.py fixHost5B bash tools/host5-check.sh
bash tools/mac-math-checks.sh clamp fail dusk day
python3 -B tools/math-review.py
bash tools/afterwards.sh verify roles
