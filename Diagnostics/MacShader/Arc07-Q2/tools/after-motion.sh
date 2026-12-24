#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
python3 -Bu tools/motion-metrics.py motionb0 motionb1 motionx0 motionx1
python3 -Bu tools/cross-pixels.py q1b q1x q2a{0,1} q2b{0,1} q2c{0,1} q2d{0,1} q2xi{0,1} q2x{0,1} motionb{0,1} motionx{0,1}
test -e analysis/panel-plan.json || python3 -Bu tools/paired_screens.py plan
python3 -Bu tools/paired_screens.py write
