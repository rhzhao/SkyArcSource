#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
bash tools/abq.sh
python3 -Bu tools/wall-gate.py q2a0 q2a1 >logs/ab-wallgate.log
python3 -Bu tools/imagepairs.py q2a0 q2a1 q2b0 q2b1
