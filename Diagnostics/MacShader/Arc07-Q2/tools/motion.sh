#!/bin/bash
# Preselected motion tracks. Surface pixels are captured once, never reused as timing trials.
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for period in 0 1;do
 bash tools/seq-motion.sh motionb$period "$period" native03 548 580 read F B1 Bm W1 a_R2C a_W1 C2 DB XI XI2 F
 bash tools/seqx.sh motionx$period "$period" x04 306 339 read XF X1 X2 XF
done
