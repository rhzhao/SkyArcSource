#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
for period in 0 1;do
 p=t2e$period
 bash tools/read.sh "q2e$period" "$period" native03 F e_F a_R2C e_a_R2C F
 bash tools/timing.sh "$p" "$period" native03 F F e_F a_R2C e_a_R2C F
 python3 -Bu tools/contrast.py "$p" "${p}up,${p}down" a_R2C:e_a_R2C e_F:e_a_R2C
done
