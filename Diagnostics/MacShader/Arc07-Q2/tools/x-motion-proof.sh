#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
b=(xold{0,1} xlake{0,1} xeast{0,1} xlast{0,1})
bash jobs/E1/extra/replay.sh series "${b[@]}"
bash jobs/X/repair/main.sh "${b[@]}"
python3 -Bu tools/screen-fixed.py "${b[@]}"
python3 -Bu tools/x-motion.py "${b[@]}"
