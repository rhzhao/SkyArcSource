#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
p=t2e1
bash tools/read.sh q2e1 1 native03 F e_F a_R2C e_a_R2C e_F F
bash tools/timing.sh "$p" 1 native03 F F e_F a_R2C e_a_R2C e_F F
python3 -Bu tools/contrast.py "$p" t2e1up,t2e1down a_R2C:e_a_R2C
python3 -Bu tools/deferred.py 1
bash tools/late-tests.sh tc
bash tools/extra-report.sh
