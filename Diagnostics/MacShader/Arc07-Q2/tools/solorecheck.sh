#!/bin/bash
# Two fresh runs of all slots. One bracket for each arm, no readback.
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
for p in "$@"; do
  prefix=t2isolated$p
  bash tools/timing.sh "$prefix" "$p" native03 F F a_R2H F a_R2O F a_R2G F a_R2W F a_R2C F a_W1 F
  python3 -B tools/contrast.py "$prefix" "${prefix}up,${prefix}down" a_R2W:a_R2C a_W1:a_R2C a_R2H:a_R2C a_R2G:a_R2C a_R2O:a_R2C
  python3 -B tools/within.py "$prefix" a_R2W:a_R2C a_W1:a_R2C a_R2H:a_R2C a_R2G:a_R2C a_R2O:a_R2C
done
