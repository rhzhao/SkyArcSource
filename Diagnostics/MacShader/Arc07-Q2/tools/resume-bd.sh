#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
p=t2e0
python3 -Bu tools/stats.py "$p" t2e0up t2e0down
python3 -Bu tools/inspect3.py t2e0up t2e0down
python3 -Bu tools/contrast.py "$p" t2e0up,t2e0down a_R2C:e_a_R2C
python3 -Bu tools/deferred.py 0
python3 -Bu tools/check-route.py
python3 -Bu tools/fixed_recap.py r1 r1x confirm1 t2a{0,1} t2b{0,1} t2x{0,1} t2xi{0,1} t2solo{0,1}
bash tools/comparisons.sh r1x confirm1 t2a{0,1} t2b{0,1} t2x{0,1} t2xi{0,1} t2solo{0,1} t2e0
