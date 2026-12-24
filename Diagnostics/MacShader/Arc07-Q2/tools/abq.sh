#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
for period in 0 1; do
 lab=q2a$period
 python3 -Bu tools/run3.py "$lab" F e_F a_R2N a_R2C a_R2W a_R2P a_P1 a_W1 a_R2K a_R2Kpos a_R2D a_R2Dpos a_R2E a_R2Eneg a_W1K a_W1Kpos a_W1D a_W1Dpos F --period "$period" --binary native03 --read --pts 211,300,314,325,344,425,490,523,534,540,550,558,565,575,590,610
 python3 -Bu tools/audit.py "$lab"
 python3 -Bu tools/inspect3.py "$lab"
 lab=q2b$period
 python3 -Bu tools/run3.py "$lab" F W0 W1 Wbn Wb Wn Wm B0 Bm B1 F --period "$period" --binary native03 --read
 python3 -Bu tools/audit.py "$lab"
 python3 -Bu tools/inspect3.py "$lab"
done
