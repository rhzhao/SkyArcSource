#!/bin/bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
python3 -Bu tools/fixed_recap.py r1 r1x confirm1 t2a{0,1} t2b{0,1} t2x{0,1} t2xi{0,1} t2solo{0,1} t2e{0,1} t2c{0,1} t2d{0,1}
bash tools/comparisons.sh r1x confirm1 t2a{0,1} t2b{0,1} t2x{0,1} t2xi{0,1} t2solo{0,1} t2e{0,1} t2c{0,1} t2d{0,1}
if [[ -e analysis/t2s1-summary.csv ]];then
 python3 -Bu tools/fixed_recap.py t2s{0,1}
 bash tools/comparisons.sh t2s{0,1}
fi
python3 -Bu tools/deferred.py 0 1
python3 -Bu tools/chronicle.py q1x q2x{0,1} motionx{0,1}
python3 -Bu tools/seqcheck.py motionx0 motionx1 motionb0 motionb1
python3 -Bu tools/recheck-slots.py q2a{0,1} t2a{0,1}{up,down} q2solo{0,1} t2solo{0,1}{up,down} q2e{0,1} t2e{0,1}{up,down} motionb{0,1}
